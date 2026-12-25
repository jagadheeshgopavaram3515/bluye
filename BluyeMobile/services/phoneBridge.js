import RealtimeClient, { CONNECTION_STATE } from './realtime';
import { executeCommand } from './phoneCommands';
import { diagnosticLog, setWebSocketDiagnosticState } from './diagnostics';

const CONNECT_TIMEOUT_MS = 10000;

let client = null;
let currentSettings = null;
let wasConnected = false;
let pendingGps = null;
const stateListeners = new Set();

function emit(state) {
  stateListeners.forEach((listener) => listener(state));
}

function ensureClient(settings) {
  const nextSettings = settings || currentSettings;
  if (!nextSettings) return null;

  currentSettings = nextSettings;
  if (client) return client;

  client = new RealtimeClient(currentSettings, {
    enabled: true,
    commandHandler: executeCommand,
  });
  client.onStateChange((state) => {
    emit(state);
    setWebSocketDiagnosticState({
      connected: state === CONNECTION_STATE.OPEN,
      readyState: client ? client.getReadyState() : -1,
    });
    if (state === CONNECTION_STATE.OPEN) {
      diagnosticLog(wasConnected ? 'PHONE_BRIDGE_RECONNECTED' : 'PHONE_BRIDGE_CONNECTED');
      diagnosticLog('WEBSOCKET_CONNECTED');
      wasConnected = true;
      if (pendingGps) {
        const latest = pendingGps;
        pendingGps = null;
        const sent = client.sendGps(latest);
        diagnosticLog(sent ? 'GPS_SEND_SUCCESS' : 'GPS_SEND_FAILED', {
          source: 'pending_flush',
          send_result: sent ? 'success' : 'failed',
        });
      }
    } else if (state === CONNECTION_STATE.CLOSED || state === CONNECTION_STATE.ERROR) {
      if (wasConnected) diagnosticLog('PHONE_BRIDGE_DISCONNECTED', { state });
      diagnosticLog('WEBSOCKET_DISCONNECTED', { state });
      diagnosticLog('PHONE_BRIDGE_RECONNECTING', { state });
    }
  });
  return client;
}

function waitForOpen(bridge, timeoutMs = CONNECT_TIMEOUT_MS) {
  if (!bridge) return Promise.resolve(false);
  if (bridge.isConnected()) return Promise.resolve(true);
  return new Promise((resolve) => {
    let done = false;
    const finish = (ok) => {
      if (done) return;
      done = true;
      clearTimeout(timer);
      unsubscribe();
      resolve(ok);
    };
    const unsubscribe = onPhoneBridgeState((state) => {
      if (state === CONNECTION_STATE.OPEN) finish(true);
      if (state === CONNECTION_STATE.ERROR) finish(false);
    });
    const timer = setTimeout(() => finish(bridge.isConnected()), timeoutMs);
    bridge.connect();
  });
}

export function configurePhoneBridge(settings) {
  if (currentSettings && settings && currentSettings !== settings && client) {
    client.disconnect();
    client = null;
    wasConnected = false;
  }
  currentSettings = settings || currentSettings;
  return ensureClient(currentSettings);
}

export function connectPhoneBridge(settings) {
  const bridge = ensureClient(settings);
  if (!bridge) return null;
  bridge.connect();
  return bridge;
}

export function disconnectPhoneBridge() {
  if (client) {
    client.disconnect();
    client = null;
  }
  wasConnected = false;
  pendingGps = null;
}

export function sendPhoneGps(location) {
  const bridge = ensureClient(currentSettings);
  if (!bridge || !location) {
    diagnosticLog('GPS_SEND_FAILED', { reason: 'bridge_not_configured', send_result: 'failed' });
    return false;
  }
  if (!bridge.isConnected()) {
    pendingGps = location;
    bridge.connect();
    diagnosticLog('GPS_SEND_FAILED', { reason: 'websocket_not_open', send_result: 'failed' });
    return false;
  }
  const sent = bridge.sendGps(location);
  diagnosticLog(sent ? 'GPS_SEND_SUCCESS' : 'GPS_SEND_FAILED', {
    reason: sent ? undefined : 'send_returned_false',
    send_result: sent ? 'success' : 'failed',
  });
  return sent;
}

export async function sendPhoneGpsAwait(location, { settings, source = 'background_task', timeoutMs = CONNECT_TIMEOUT_MS } = {}) {
  const bridge = ensureClient(settings || currentSettings);
  if (!bridge || !location) {
    diagnosticLog('GPS_SEND_FAILED', { source, reason: 'bridge_not_configured', send_result: 'failed' });
    return false;
  }
  if (!bridge.isConnected()) {
    bridge.connect();
    const opened = await waitForOpen(bridge, timeoutMs);
    if (!opened) {
      pendingGps = location;
      diagnosticLog('GPS_SEND_FAILED', { source, reason: 'connection_timeout', send_result: 'failed' });
      return false;
    }
  }
  const sent = bridge.sendGps(location);
  diagnosticLog(sent ? 'GPS_SEND_SUCCESS' : 'GPS_SEND_FAILED', {
    source,
    reason: sent ? undefined : 'send_returned_false',
    send_result: sent ? 'success' : 'failed',
  });
  return sent;
}

export function isPhoneBridgeConnected() {
  return !!client && client.isConnected();
}

export function getPhoneBridgeReadyState() {
  return client ? client.getReadyState() : -1;
}

export function onPhoneBridgeState(listener) {
  stateListeners.add(listener);
  return () => stateListeners.delete(listener);
}
