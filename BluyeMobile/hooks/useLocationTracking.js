import { useCallback, useEffect, useRef, useState } from 'react';
import { AppState } from 'react-native';

import {
  GPS_STATUS,
  getCurrentLocation,
  getGpsStatus,
  requestPermission,
  startLocationTracking,
  stopLocationTracking,
} from '../services/locationService';
import RealtimeClient, { CONNECTION_STATE } from '../services/realtime';

// Streaming thresholds — a frame is only sent when the reading has changed
// "significantly" AND at least this many ms have passed since the last send.
const MIN_SEND_INTERVAL_MS = 1000;
const MIN_DISTANCE_METERS = 2;
const MIN_HEADING_DEGREES = 5;
const MIN_SPEED_DELTA = 1; // m/s

// GPS heartbeat — even when the phone is perfectly still we re-send the last fix
// at least this often so the backend never falsely times the stream out. Must be
// comfortably under the backend's MOBILE_GPS_TIMEOUT_SECONDS (default 20s).
const HEARTBEAT_MS = 5000;
// The heartbeat loop ticks faster than HEARTBEAT_MS so the actual gap between
// sends stays at/below HEARTBEAT_MS rather than up to 2x it.
const HEARTBEAT_TICK_MS = 1000;

// Background tracking is deferred (Phase 3, Feature 5 — architecture only).
// When implemented this task name would register an expo-task-manager task via
// Location.startLocationUpdatesAsync(BACKGROUND_TASK_NAME, ...). Not wired yet.
export const BACKGROUND_TASK_NAME = 'bluye-gps-background';

function toRad(deg) {
  return (deg * Math.PI) / 180;
}

function distanceMeters(a, b) {
  if (!a || !b) return Infinity;
  const R = 6371000;
  const dLat = toRad(b.latitude - a.latitude);
  const dLon = toRad(b.longitude - a.longitude);
  const lat1 = toRad(a.latitude);
  const lat2 = toRad(b.latitude);
  const h =
    Math.sin(dLat / 2) ** 2 +
    Math.cos(lat1) * Math.cos(lat2) * Math.sin(dLon / 2) ** 2;
  return 2 * R * Math.asin(Math.sqrt(h));
}

// True on the first reading, or when position/heading/speed changed enough
// to be worth streaming to the Pi.
function hasMovedSignificantly(prev, next) {
  if (!prev) return true;
  if (distanceMeters(prev, next) >= MIN_DISTANCE_METERS) return true;
  if (
    typeof prev.heading === 'number' &&
    typeof next.heading === 'number' &&
    Math.abs(prev.heading - next.heading) >= MIN_HEADING_DEGREES
  ) {
    return true;
  }
  if (
    typeof prev.speed === 'number' &&
    typeof next.speed === 'number' &&
    Math.abs(prev.speed - next.speed) >= MIN_SPEED_DELTA
  ) {
    return true;
  }
  return false;
}

export default function useLocationTracking(settings) {
  const [gpsStatus, setGpsStatus] = useState(GPS_STATUS.UNKNOWN);
  const [location, setLocation] = useState(null);
  const [isTracking, setIsTracking] = useState(false);
  const [wsState, setWsState] = useState(CONNECTION_STATE.DISABLED);

  const clientRef = useRef(null);
  const lastSentRef = useRef({ location: null, time: 0 });
  const lastLocationRef = useRef(null); // most recent reading (for heartbeats)
  const heartbeatRef = useRef(null); // heartbeat interval handle
  const appStateSubRef = useRef(null); // AppState subscription
  const appStateRef = useRef(AppState.currentState);

  // Reflect the current permission/services state on mount (no prompt).
  useEffect(() => {
    let active = true;
    getGpsStatus()
      .then((status) => {
        if (active) setGpsStatus(status);
      })
      .catch(() => {});
    return () => {
      active = false;
    };
  }, []);

  // Write one frame to the open socket and record it as the last send. All send
  // paths (movement + heartbeat) funnel through here. Reads only refs, so it is
  // stable and never sees a stale closure.
  const sendFrame = useCallback((loc) => {
    const client = clientRef.current;
    if (!client || !client.isConnected() || !loc) return false;
    if (client.sendGps(loc)) {
      lastSentRef.current = { location: loc, time: Date.now() };
      console.log('GPS_SENT');
      return true;
    }
    return false;
  }, []);

  // Handles each GPS reading from the watcher: refresh the UI + last-known fix,
  // then stream to the Pi when moved significantly OR the heartbeat window has
  // elapsed. Does NOT reconnect — it reuses the single socket opened in start().
  const handleLocation = useCallback(
    (loc) => {
      setLocation(loc);
      lastLocationRef.current = loc;
      console.log('GPS_UPDATE', loc.latitude, loc.longitude);

      const client = clientRef.current;
      if (!client || !client.isConnected()) return;

      const last = lastSentRef.current;
      const now = Date.now();
      const moved = hasMovedSignificantly(last.location, loc);
      const heartbeatDue = !last.time || now - last.time >= HEARTBEAT_MS;
      if (!moved && !heartbeatDue) return;
      // Throttle movement-only sends so GPS jitter can't flood the socket; a due
      // heartbeat always goes through.
      if (moved && !heartbeatDue && last.time && now - last.time < MIN_SEND_INTERVAL_MS) {
        return;
      }
      sendFrame(loc);
    },
    [sendFrame]
  );

  // Heartbeat tick: while connected, if no frame has gone out for HEARTBEAT_MS,
  // re-send the last known fix so a stationary phone stays "connected".
  const heartbeatTick = useCallback(() => {
    const client = clientRef.current;
    if (!client || !client.isConnected()) return;
    const loc = lastLocationRef.current;
    if (!loc) return;
    const last = lastSentRef.current;
    const now = Date.now();
    if (last.time && now - last.time < HEARTBEAT_MS) return; // a recent send keeps it fresh
    console.log('GPS_HEARTBEAT');
    sendFrame(loc);
  }, [sendFrame]);

  // Start the foreground watcher + heartbeat loop. Idempotent; does not touch the
  // socket (that is owned by start()/stop()). Used on resume from background too.
  const beginWatch = useCallback(async () => {
    await startLocationTracking(handleLocation);
    if (heartbeatRef.current) clearInterval(heartbeatRef.current);
    heartbeatRef.current = setInterval(heartbeatTick, HEARTBEAT_TICK_MS);
  }, [handleLocation, heartbeatTick]);

  // Pause the watcher + heartbeat WITHOUT dropping the socket, so a graceful
  // background pause can resume instantly.
  const endWatch = useCallback(async () => {
    if (heartbeatRef.current) {
      clearInterval(heartbeatRef.current);
      heartbeatRef.current = null;
    }
    await stopLocationTracking();
  }, []);

  const start = useCallback(async () => {
    const status = await requestPermission();
    setGpsStatus(status);
    if (status === GPS_STATUS.DENIED) {
      return { ok: false, status };
    }

    // Open ONE dedicated realtime connection for the GPS bridge and reuse it for
    // the whole session. It only reconnects on socket close/error (handled inside
    // RealtimeClient) — never per GPS frame.
    const client = new RealtimeClient(settings, { enabled: true });
    client.onStateChange((s) => {
      setWsState(s);
      console.log('WS_STATE', client.getReadyState());
      if (s === CONNECTION_STATE.OPEN && lastLocationRef.current) {
        sendFrame(lastLocationRef.current);
      }
    });
    client.connect();
    clientRef.current = client;
    lastSentRef.current = { location: null, time: 0 };
    lastLocationRef.current = null;

    // Seed an immediate reading, then watch for changes.
    try {
      const current = await getCurrentLocation();
      if (current) handleLocation(current);
    } catch {
      // ignore — the watcher below will deliver readings shortly
    }
    await beginWatch();
    setIsTracking(true);

    // Pause tracking in the background; resume automatically on return. The
    // socket is left intact across the pause and reconnected on resume if the OS
    // dropped it.
    if (appStateSubRef.current) appStateSubRef.current.remove();
    appStateSubRef.current = AppState.addEventListener('change', (next) => {
      const prev = appStateRef.current;
      appStateRef.current = next;
      if (!clientRef.current) return;
      if (next === 'active' && prev !== 'active') {
        clientRef.current.connect(); // no-op if the socket is still open
        beginWatch();
      } else if (next !== 'active' && prev === 'active') {
        endWatch();
      }
    });

    return { ok: true, status };
  }, [settings, handleLocation, beginWatch, endWatch]);

  const stop = useCallback(async () => {
    if (appStateSubRef.current) {
      appStateSubRef.current.remove();
      appStateSubRef.current = null;
    }
    await endWatch();
    if (clientRef.current) {
      clientRef.current.disconnect();
      clientRef.current = null;
    }
    setIsTracking(false);
    setWsState(CONNECTION_STATE.DISABLED);
  }, [endWatch]);

  // Ensure tracking + socket are torn down if the owner unmounts.
  useEffect(() => {
    return () => {
      if (appStateSubRef.current) {
        appStateSubRef.current.remove();
        appStateSubRef.current = null;
      }
      if (heartbeatRef.current) {
        clearInterval(heartbeatRef.current);
        heartbeatRef.current = null;
      }
      stopLocationTracking();
      if (clientRef.current) {
        clientRef.current.disconnect();
        clientRef.current = null;
      }
    };
  }, []);

  return { start, stop, isTracking, gpsStatus, location, wsState };
}
