import AsyncStorage from '@react-native-async-storage/async-storage';

import { normalizeMobileWsUrl } from '../services/realtime';

const STORAGE_KEY = '@bluye_mobile_settings';

export const DEFAULT_SETTINGS = {
  ipAddress: '192.168.29.226',
  backendPort: '8080',
  dashboardPort: '3000',
  wsUrl: 'ws://192.168.29.226:8080/ws/mobile',
  navApiKey: '',
};

export async function loadSettings() {
  const saved = await AsyncStorage.getItem(STORAGE_KEY);

  if (!saved) {
    return DEFAULT_SETTINGS;
  }

  const merged = {
    ...DEFAULT_SETTINGS,
    ...JSON.parse(saved),
  };

  // Migrate legacy/empty wsUrl (e.g. an old ".../ws") onto /ws/mobile and
  // persist the correction once so it never re-derives the wrong path.
  const migratedWsUrl = normalizeMobileWsUrl(merged);
  if (migratedWsUrl !== merged.wsUrl) {
    merged.wsUrl = migratedWsUrl;
    try {
      await AsyncStorage.setItem(STORAGE_KEY, JSON.stringify(merged));
    } catch {
      // Non-fatal: runtime normalization in getRealtimeUrl still guarantees
      // the correct path even if this one-time re-persist fails.
    }
  }

  return merged;
}

export async function saveSettings(nextSettings) {
  const cleaned = {
    ipAddress: nextSettings.ipAddress.trim(),
    backendPort: nextSettings.backendPort.trim(),
    dashboardPort: nextSettings.dashboardPort.trim(),
    wsUrl: (nextSettings.wsUrl ?? '').trim(),
    navApiKey: (nextSettings.navApiKey ?? '').trim(),
  };

  // Force the mobile GPS path regardless of what was typed/cleared, so a blank
  // or ".../ws" entry can never be persisted.
  cleaned.wsUrl = normalizeMobileWsUrl(cleaned);

  await AsyncStorage.setItem(STORAGE_KEY, JSON.stringify(cleaned));
  return cleaned;
}

export async function resetSettings() {
  await AsyncStorage.setItem(STORAGE_KEY, JSON.stringify(DEFAULT_SETTINGS));
  return DEFAULT_SETTINGS;
}
