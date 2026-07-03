import { useCallback, useEffect, useRef, useState } from 'react';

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

  // Handles each GPS update: always refresh the UI, stream to the Pi only when
  // connected, changed significantly, and past the 1s throttle window.
  const handleLocation = useCallback((loc) => {
    setLocation(loc);
    const client = clientRef.current;
    if (!client || !client.isConnected()) return;

    const last = lastSentRef.current;
    const now = Date.now();
    if (last.time && now - last.time < MIN_SEND_INTERVAL_MS) return;
    if (!hasMovedSignificantly(last.location, loc)) return;

    if (client.sendGps(loc)) {
      lastSentRef.current = { location: loc, time: now };
    }
  }, []);

  const start = useCallback(async () => {
    const status = await requestPermission();
    setGpsStatus(status);
    if (status === GPS_STATUS.DENIED) {
      return { ok: false, status };
    }

    // Open a dedicated, enabled realtime connection for the GPS bridge.
    const client = new RealtimeClient(settings, { enabled: true });
    client.onStateChange(setWsState);
    client.connect();
    clientRef.current = client;
    lastSentRef.current = { location: null, time: 0 };

    // Seed an immediate reading, then watch for changes.
    try {
      const current = await getCurrentLocation();
      if (current) handleLocation(current);
    } catch {
      // ignore — the watcher below will deliver readings shortly
    }
    await startLocationTracking(handleLocation);
    setIsTracking(true);
    return { ok: true, status };
  }, [settings, handleLocation]);

  const stop = useCallback(async () => {
    await stopLocationTracking();
    if (clientRef.current) {
      clientRef.current.disconnect();
      clientRef.current = null;
    }
    setIsTracking(false);
    setWsState(CONNECTION_STATE.DISABLED);
  }, []);

  // Ensure tracking + socket are torn down if the owner unmounts.
  useEffect(() => {
    return () => {
      stopLocationTracking();
      if (clientRef.current) {
        clientRef.current.disconnect();
        clientRef.current = null;
      }
    };
  }, []);

  return { start, stop, isTracking, gpsStatus, location, wsState };
}
