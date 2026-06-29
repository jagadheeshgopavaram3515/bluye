import AsyncStorage from '@react-native-async-storage/async-storage';
import { useCallback, useEffect, useState } from 'react';

const STORAGE_KEY = '@bluye_mobile_settings';

export const DEFAULT_SETTINGS = {
  ipAddress: '192.168.x.x',
  backendPort: '8080',
  dashboardPort: '3000',
};

export default function useSettings() {
  const [value, setValue] = useState(DEFAULT_SETTINGS);
  const [loaded, setLoaded] = useState(false);

  useEffect(() => {
    async function load() {
      try {
        const saved = await AsyncStorage.getItem(STORAGE_KEY);
        if (saved) {
          setValue({ ...DEFAULT_SETTINGS, ...JSON.parse(saved) });
        }
      } catch (error) {
        console.warn('Could not load settings:', error);
      } finally {
        setLoaded(true);
      }
    }

    load();
  }, []);

  const save = useCallback(async (nextValue) => {
    const cleaned = {
      ipAddress: nextValue.ipAddress.trim(),
      backendPort: nextValue.backendPort.trim(),
      dashboardPort: nextValue.dashboardPort.trim(),
    };
    await AsyncStorage.setItem(STORAGE_KEY, JSON.stringify(cleaned));
    setValue(cleaned);
  }, []);

  return { value, loaded, save };
}
