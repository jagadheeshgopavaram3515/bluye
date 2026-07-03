import AsyncStorage from '@react-native-async-storage/async-storage';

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

  return {
    ...DEFAULT_SETTINGS,
    ...JSON.parse(saved),
  };
}

export async function saveSettings(nextSettings) {
  const cleaned = {
    ipAddress: nextSettings.ipAddress.trim(),
    backendPort: nextSettings.backendPort.trim(),
    dashboardPort: nextSettings.dashboardPort.trim(),
    wsUrl: (nextSettings.wsUrl ?? DEFAULT_SETTINGS.wsUrl).trim(),
    navApiKey: (nextSettings.navApiKey ?? '').trim(),
  };

  await AsyncStorage.setItem(STORAGE_KEY, JSON.stringify(cleaned));
  return cleaned;
}

export async function resetSettings() {
  await AsyncStorage.setItem(STORAGE_KEY, JSON.stringify(DEFAULT_SETTINGS));
  return DEFAULT_SETTINGS;
}
