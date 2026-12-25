// Location service: owns the native Android background location service.
import AsyncStorage from '@react-native-async-storage/async-storage';
import * as Location from 'expo-location';
import { PermissionsAndroid, Platform } from 'react-native';

import { BACKGROUND_LOCATION_TASK } from './backgroundLocationTask';
import { configurePhoneBridge, connectPhoneBridge, disconnectPhoneBridge } from './phoneBridge';
import { diagnosticLog, setLocationServiceActive } from './diagnostics';

const GPS_ENABLED_KEY = '@bluye_gps_bridge_enabled';

export const GPS_STATUS = {
  ENABLED: 'enabled',
  DISABLED: 'disabled',
  DENIED: 'denied',
  BACKGROUND_DENIED: 'background_denied',
  UNKNOWN: 'unknown',
};

const DEFAULT_LOCATION_OPTIONS = {
  accuracy: Location.Accuracy.High,
  timeInterval: 1000,
  distanceInterval: 2,
};

const BACKGROUND_LOCATION_OPTIONS = {
  ...DEFAULT_LOCATION_OPTIONS,
  pausesUpdatesAutomatically: false,
  foregroundService: {
    notificationTitle: 'Bluye GPS bridge active',
    notificationBody: 'Streaming ride location to Bluye while the phone is locked.',
    notificationColor: '#22D3EE',
  },
};

function toLocation(reading) {
  if (!reading || !reading.coords) return null;
  const { coords, timestamp } = reading;
  return {
    latitude: coords.latitude,
    longitude: coords.longitude,
    speed: coords.speed ?? null,
    heading: coords.heading ?? null,
    accuracy: coords.accuracy ?? null,
    timestamp: timestamp ?? null,
  };
}

async function setGpsBridgeEnabled(enabled) {
  try {
    await AsyncStorage.setItem(GPS_ENABLED_KEY, enabled ? 'true' : 'false');
  } catch {
    // Non-fatal: explicit runtime start/stop still takes effect.
  }
}

async function shouldResumeGpsBridge() {
  try {
    if ((await AsyncStorage.getItem(GPS_ENABLED_KEY)) === 'true') return true;
  } catch {}
  return Location.hasStartedLocationUpdatesAsync(BACKGROUND_LOCATION_TASK);
}

export async function requestPermission() {
  const { status } = await Location.requestForegroundPermissionsAsync();
  if (status !== 'granted') return GPS_STATUS.DENIED;
  const servicesOn = await Location.hasServicesEnabledAsync();
  return servicesOn ? GPS_STATUS.ENABLED : GPS_STATUS.DISABLED;
}

export async function requestBackgroundPermission() {
  const foreground = await requestPermission();
  if (foreground !== GPS_STATUS.ENABLED) return foreground;
  if (Platform.OS === 'android' && Platform.Version >= 33) {
    await PermissionsAndroid.request(PermissionsAndroid.PERMISSIONS.POST_NOTIFICATIONS);
  }
  const { status } = await Location.requestBackgroundPermissionsAsync();
  return status === 'granted' ? GPS_STATUS.ENABLED : GPS_STATUS.BACKGROUND_DENIED;
}

export async function getGpsStatus() {
  const { status } = await Location.getForegroundPermissionsAsync();
  if (status !== 'granted') return GPS_STATUS.DENIED;
  const servicesOn = await Location.hasServicesEnabledAsync();
  return servicesOn ? GPS_STATUS.ENABLED : GPS_STATUS.DISABLED;
}

async function hasBackgroundAccess() {
  const foreground = await Location.getForegroundPermissionsAsync();
  if (foreground.status !== 'granted') return false;
  const background = await Location.getBackgroundPermissionsAsync();
  if (background.status !== 'granted') return false;
  return Location.hasServicesEnabledAsync();
}

export async function getCurrentLocation(options = {}) {
  const reading = await Location.getCurrentPositionAsync({
    accuracy: Location.Accuracy.High,
    ...options,
  });
  return toLocation(reading);
}

export async function isBackgroundLocationRunning() {
  return Location.hasStartedLocationUpdatesAsync(BACKGROUND_LOCATION_TASK);
}

export async function startBackgroundLocationTracking(options = {}) {
  const started = await Location.hasStartedLocationUpdatesAsync(BACKGROUND_LOCATION_TASK);
  if (started) {
    setLocationServiceActive(true);
    diagnosticLog('BACKGROUND_LOCATION_STARTED', { task: BACKGROUND_LOCATION_TASK, already_started: true });
    return true;
  }
  await Location.startLocationUpdatesAsync(BACKGROUND_LOCATION_TASK, {
    ...BACKGROUND_LOCATION_OPTIONS,
    ...options,
  });
  setLocationServiceActive(true);
  diagnosticLog('BACKGROUND_LOCATION_STARTED', { task: BACKGROUND_LOCATION_TASK });
  return true;
}

export async function stopBackgroundLocationTracking() {
  const started = await Location.hasStartedLocationUpdatesAsync(BACKGROUND_LOCATION_TASK);
  if (started) {
    await Location.stopLocationUpdatesAsync(BACKGROUND_LOCATION_TASK);
  }
  setLocationServiceActive(false);
  diagnosticLog('FOREGROUND_SERVICE_STOPPED', { task: BACKGROUND_LOCATION_TASK, was_started: started });
}

export async function startGpsBridge(settings) {
  await setGpsBridgeEnabled(true);
  configurePhoneBridge(settings);
  connectPhoneBridge(settings);
  await startBackgroundLocationTracking();
  return { ok: true, status: GPS_STATUS.ENABLED };
}

export async function resumeGpsBridge(settings) {
  try {
    if (!(await shouldResumeGpsBridge())) {
      return { ok: false, status: GPS_STATUS.DISABLED };
    }
    if (!(await hasBackgroundAccess())) {
      setLocationServiceActive(false);
      return { ok: false, status: GPS_STATUS.BACKGROUND_DENIED };
    }
    await startGpsBridge(settings);
    return { ok: true, status: GPS_STATUS.ENABLED };
  } catch (error) {
    diagnosticLog('BACKGROUND_LOCATION_ERROR', {
      phase: 'resume',
      message: String(error?.message || error),
    });
    return { ok: false, status: GPS_STATUS.DISABLED };
  }
}

export async function stopGpsBridge() {
  await setGpsBridgeEnabled(false);
  await stopBackgroundLocationTracking();
  disconnectPhoneBridge();
}

// Compatibility shims for older imports. Foreground watch is no longer used for
// GPS delivery; Android background location is the authoritative mechanism.
export async function startLocationTracking() {
  return null;
}

export async function stopLocationTracking() {}

export function isTracking() {
  return false;
}
