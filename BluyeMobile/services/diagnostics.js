import AsyncStorage from '@react-native-async-storage/async-storage';
import { AppState } from 'react-native';

const STORAGE_KEY = '@bluye_gps_diagnostics';
const MAX_EVENTS = 100;

let locationServiceActive = false;
let websocketConnected = false;
let websocketReadyState = -1;
const listeners = new Set();

export function setLocationServiceActive(active) {
  locationServiceActive = !!active;
}

export function setWebSocketDiagnosticState({ connected, readyState } = {}) {
  if (typeof connected === 'boolean') websocketConnected = connected;
  if (typeof readyState === 'number') websocketReadyState = readyState;
}

function sanitizeExtra(extra = {}) {
  const clean = { ...extra };
  delete clean.latitude;
  delete clean.longitude;
  delete clean.coords;
  delete clean.location;
  return clean;
}

function notify(events) {
  listeners.forEach((listener) => listener(events));
}

async function persist(record) {
  try {
    const raw = await AsyncStorage.getItem(STORAGE_KEY);
    const events = raw ? JSON.parse(raw) : [];
    const next = Array.isArray(events)
      ? [...events, record].slice(-MAX_EVENTS)
      : [record];
    await AsyncStorage.setItem(STORAGE_KEY, JSON.stringify(next));
    notify(next);
  } catch {
    // Diagnostics must never affect GPS delivery.
  }
}

export function diagnosticLog(event, extra = {}) {
  const record = {
    event,
    ts: new Date().toISOString(),
    app_state: AppState.currentState,
    background_task_registered: true,
    location_updates_started: locationServiceActive,
    websocket_state: websocketReadyState,
    websocket_connected: websocketConnected,
    ...sanitizeExtra(extra),
  };
  console.log(JSON.stringify(record));
  persist(record);
  return record;
}

export async function getDiagnosticEvents() {
  try {
    const raw = await AsyncStorage.getItem(STORAGE_KEY);
    const events = raw ? JSON.parse(raw) : [];
    return Array.isArray(events) ? events.slice(-MAX_EVENTS) : [];
  } catch {
    return [];
  }
}

export function summarizeDiagnosticEvents(events = []) {
  const latest = (name) => [...events].reverse().find((item) => item?.event === name);
  const lastError = [...events].reverse().find((item) => (
    item?.event === 'BACKGROUND_LOCATION_ERROR' ||
    item?.event === 'WEBSOCKET_ERROR' ||
    item?.event === 'GPS_SEND_FAILED'
  ));
  return {
    lastBackgroundLocationUpdate: latest('BACKGROUND_LOCATION_UPDATE') || null,
    lastGpsSendSuccess: latest('GPS_SEND_SUCCESS') || null,
    lastGpsSendFailed: latest('GPS_SEND_FAILED') || null,
    lastWebSocketConnected: latest('WEBSOCKET_CONNECTED') || null,
    lastWebSocketDisconnected: latest('WEBSOCKET_DISCONNECTED') || null,
    lastError: lastError || null,
  };
}

export function onDiagnosticEvents(listener) {
  listeners.add(listener);
  getDiagnosticEvents().then(listener).catch(() => {});
  return () => listeners.delete(listener);
}
