// Realtime client — architecture scaffold for future WebSocket support
// (Phase 2, Feature 5).
//
// IMPORTANT: This is NOT wired into any screen. Existing polling (useHealth,
// useDashboardState, useSystemStats, useLogs) remains the source of truth.
// This exists so realtime can be layered in later without reworking callers:
// a screen can subscribe to a topic and, once a live socket is connected,
// transparently receive pushes instead of poll results.
//
// React Native ships a global WebSocket, so no dependency is required. The
// client is DISABLED by default (enabled: false) and connect() is a no-op
// until explicitly turned on.

import { getBackendUrl } from './api';

// Topics carried over the socket. The GPS bridge (Phase 3) streams on
// GPS_UPDATE; the Pi dashboard subscribes to it.
export const TOPICS = {
  GPS_UPDATE: 'gps_update',
};

// The mobile GPS bridge has EXACTLY one valid backend path. Everything below
// funnels the URL onto it so the phone can never connect to /ws (the chat socket)
// or any stale path — the cause of intermittent/complete GPS failure when wsUrl
// is empty, reset, or a legacy value.
export const WS_MOBILE_PATH = '/ws/mobile';

// ws://host:port/ws/mobile derived purely from the backend ip/port settings.
export function deriveMobileWsUrl(settings) {
  return `${getBackendUrl(settings).replace(/^http/, 'ws')}${WS_MOBILE_PATH}`;
}

// Force any configured wsUrl onto the canonical /ws/mobile path. Empty or
// unparseable input falls back to the derived URL. Idempotent, so re-running it
// on an already-correct value is a no-op. This is the single source of truth.
export function normalizeMobileWsUrl(settings) {
  const raw = (settings?.wsUrl ?? '').trim();
  if (!raw) return deriveMobileWsUrl(settings);
  const origin = raw.replace(/\/+$/, '').match(/^(wss?:\/\/[^/]+)/i);
  if (!origin) return deriveMobileWsUrl(settings); // not a ws:// URL → derive
  return `${origin[1]}${WS_MOBILE_PATH}`;
}

export function getRealtimeUrl(settings) {
  let url = normalizeMobileWsUrl(settings);
  // Req 5: hard guarantee — never hand back anything but /ws/mobile.
  if (!url.endsWith(WS_MOBILE_PATH)) {
    const corrected = deriveMobileWsUrl(settings);
    console.warn('WS_URL_INVALID', url, '-> auto-correcting to', corrected);
    url = corrected;
  }
  console.log('USING_WS_URL', url); // Req 4: logged on every connect (incl. startup)
  return url;
}

export const CONNECTION_STATE = {
  DISABLED: 'disabled',
  CONNECTING: 'connecting',
  OPEN: 'open',
  CLOSED: 'closed',
  ERROR: 'error',
};

const DEFAULT_OPTIONS = {
  enabled: false, // must be explicitly enabled to open a socket
  reconnect: true,
  reconnectDelayMs: 3000,
  maxReconnectDelayMs: 30000,
};

export class RealtimeClient {
  constructor(settings, options = {}) {
    this.settings = settings;
    this.options = { ...DEFAULT_OPTIONS, ...options };
    this.state = this.options.enabled
      ? CONNECTION_STATE.CLOSED
      : CONNECTION_STATE.DISABLED;
    this.socket = null;
    this.reconnectDelay = this.options.reconnectDelayMs;
    this.reconnectTimer = null;
    this.stateListeners = new Set();
    this.topicListeners = new Map(); // topic -> Set<listener>
  }

  onStateChange(listener) {
    this.stateListeners.add(listener);
    return () => this.stateListeners.delete(listener);
  }

  // Subscribe to messages for a topic. Returns an unsubscribe function.
  subscribe(topic, listener) {
    if (!this.topicListeners.has(topic)) {
      this.topicListeners.set(topic, new Set());
    }
    this.topicListeners.get(topic).add(listener);
    return () => {
      const set = this.topicListeners.get(topic);
      if (set) {
        set.delete(listener);
        if (set.size === 0) this.topicListeners.delete(topic);
      }
    };
  }

  setState(nextState) {
    this.state = nextState;
    this.stateListeners.forEach((listener) => listener(nextState));
  }

  connect() {
    if (!this.options.enabled) {
      // Scaffold guard: stays disabled until realtime mode is switched on.
      return;
    }
    if (this.socket) return;

    this.setState(CONNECTION_STATE.CONNECTING);
    try {
      const socket = new WebSocket(getRealtimeUrl(this.settings));
      this.socket = socket;

      socket.onopen = () => {
        this.reconnectDelay = this.options.reconnectDelayMs;
        this.setState(CONNECTION_STATE.OPEN);
      };

      socket.onmessage = (event) => {
        this.dispatch(event.data);
      };

      socket.onerror = () => {
        this.setState(CONNECTION_STATE.ERROR);
      };

      socket.onclose = () => {
        this.socket = null;
        this.setState(CONNECTION_STATE.CLOSED);
        this.scheduleReconnect();
      };
    } catch (error) {
      this.setState(CONNECTION_STATE.ERROR);
      this.scheduleReconnect();
    }
  }

  dispatch(raw) {
    let message;
    try {
      message = JSON.parse(raw);
    } catch {
      return; // ignore malformed frames
    }
    const listeners = this.topicListeners.get(message.topic);
    if (listeners) {
      listeners.forEach((listener) => listener(message.payload));
    }
  }

  send(topic, payload) {
    if (this.socket && this.state === CONNECTION_STATE.OPEN) {
      this.socket.send(JSON.stringify({ topic, payload }));
    }
  }

  // Convenience helper for the GPS bridge. Sends a flat frame the Pi expects:
  // { type: "gps_update", latitude, longitude, speed, heading, accuracy, timestamp }
  // Returns true if the frame was written, false if the socket wasn't open.
  sendGps(location) {
    if (!this.socket || this.state !== CONNECTION_STATE.OPEN) {
      return false;
    }
    this.socket.send(
      JSON.stringify({ type: TOPICS.GPS_UPDATE, ...location })
    );
    return true;
  }

  isConnected() {
    return this.state === CONNECTION_STATE.OPEN;
  }

  // Raw WebSocket.readyState (0 CONNECTING, 1 OPEN, 2 CLOSING, 3 CLOSED), or -1
  // when no socket exists. Used for the WS_STATE diagnostic log.
  getReadyState() {
    return this.socket ? this.socket.readyState : -1;
  }

  scheduleReconnect() {
    if (!this.options.enabled || !this.options.reconnect) return;
    if (this.reconnectTimer) return;
    this.reconnectTimer = setTimeout(() => {
      this.reconnectTimer = null;
      this.reconnectDelay = Math.min(
        this.reconnectDelay * 2,
        this.options.maxReconnectDelayMs
      );
      this.connect();
    }, this.reconnectDelay);
  }

  disconnect() {
    if (this.reconnectTimer) {
      clearTimeout(this.reconnectTimer);
      this.reconnectTimer = null;
    }
    if (this.socket) {
      this.socket.onclose = null; // prevent reconnect on manual close
      this.socket.close();
      this.socket = null;
    }
    this.setState(
      this.options.enabled ? CONNECTION_STATE.CLOSED : CONNECTION_STATE.DISABLED
    );
  }
}

export default RealtimeClient;
