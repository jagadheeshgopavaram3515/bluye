// Location service — thin wrapper over expo-location (Phase 3, Feature 2).
//
// Provides foreground GPS access only. Background tracking is intentionally
// NOT implemented here (see hooks/useLocationTracking.js for the deferred
// background architecture).

import * as Location from 'expo-location';

export const GPS_STATUS = {
  ENABLED: 'enabled', // permission granted and device location services on
  DISABLED: 'disabled', // permission granted but location services are off
  DENIED: 'denied', // foreground permission denied
  UNKNOWN: 'unknown', // not yet checked
};

// Default watch options: an update roughly every second, or every 2 meters.
const DEFAULT_WATCH_OPTIONS = {
  accuracy: Location.Accuracy.High,
  timeInterval: 1000,
  distanceInterval: 2,
};

let watchSubscription = null;

// Maps an expo-location reading to the flat shape the rest of the app uses.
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

// Requests foreground permission and reports the resulting GPS status.
export async function requestPermission() {
  const { status } = await Location.requestForegroundPermissionsAsync();
  if (status !== 'granted') {
    return GPS_STATUS.DENIED;
  }
  const servicesOn = await Location.hasServicesEnabledAsync();
  return servicesOn ? GPS_STATUS.ENABLED : GPS_STATUS.DISABLED;
}

// Checks current permission/services without prompting the user.
export async function getGpsStatus() {
  const { status } = await Location.getForegroundPermissionsAsync();
  if (status !== 'granted') {
    return GPS_STATUS.DENIED;
  }
  const servicesOn = await Location.hasServicesEnabledAsync();
  return servicesOn ? GPS_STATUS.ENABLED : GPS_STATUS.DISABLED;
}

// One-shot current position. Returns the flat location shape or null.
export async function getCurrentLocation(options = {}) {
  const reading = await Location.getCurrentPositionAsync({
    accuracy: Location.Accuracy.High,
    ...options,
  });
  return toLocation(reading);
}

// Starts watching position. `onLocation` is called with the flat location
// shape on each update. Ensures only one active subscription at a time.
export async function startLocationTracking(onLocation, options = {}) {
  await stopLocationTracking();
  watchSubscription = await Location.watchPositionAsync(
    { ...DEFAULT_WATCH_OPTIONS, ...options },
    (reading) => {
      const location = toLocation(reading);
      if (location && typeof onLocation === 'function') {
        onLocation(location);
      }
    }
  );
  return watchSubscription;
}

export async function stopLocationTracking() {
  if (watchSubscription) {
    watchSubscription.remove();
    watchSubscription = null;
  }
}

export function isTracking() {
  return watchSubscription !== null;
}
