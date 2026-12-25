import * as Location from 'expo-location';
import * as TaskManager from 'expo-task-manager';

import { loadSettings } from '../storage/settingsStorage';
import { connectPhoneBridge, sendPhoneGpsAwait } from './phoneBridge';
import { diagnosticLog } from './diagnostics';

export const BACKGROUND_LOCATION_TASK = 'bluye-background-location';

diagnosticLog('BACKGROUND_TASK_REGISTERED', { task: BACKGROUND_LOCATION_TASK });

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

TaskManager.defineTask(BACKGROUND_LOCATION_TASK, async ({ data, error }) => {
  if (error) {
    diagnosticLog('BACKGROUND_LOCATION_ERROR', { message: error.message || String(error) });
    return;
  }
  const readings = data?.locations || [];
  if (!readings.length) return;

  try {
    const settings = await loadSettings();
    connectPhoneBridge(settings);
    const locations = readings.map(toLocation).filter(Boolean);
    for (const location of locations) {
      diagnosticLog('BACKGROUND_LOCATION_UPDATE', { count: readings.length });
      await sendPhoneGpsAwait(location, { settings, source: 'background_task' });
    }
  } catch (e) {
    diagnosticLog('BACKGROUND_LOCATION_ERROR', { message: String(e?.message || e) });
  }
});

export async function isBackgroundLocationRunning() {
  return Location.hasStartedLocationUpdatesAsync(BACKGROUND_LOCATION_TASK);
}
