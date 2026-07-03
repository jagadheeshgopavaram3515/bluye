import { useCallback, useEffect, useState } from 'react';

import { DEFAULT_SETTINGS, loadSettings, resetSettings, saveSettings } from '../storage/settingsStorage';

export default function useSettings() {
  const [value, setValue] = useState(DEFAULT_SETTINGS);
  const [loaded, setLoaded] = useState(false);

  useEffect(() => {
    async function load() {
      try {
        setValue(await loadSettings());
      } catch (error) {
        console.warn('Could not load settings:', error);
      } finally {
        setLoaded(true);
      }
    }

    load();
  }, []);

  const save = useCallback(async (nextValue) => {
    const cleaned = await saveSettings(nextValue);
    setValue(cleaned);
  }, []);

  const reset = useCallback(async () => {
    const defaults = await resetSettings();
    setValue(defaults);
  }, []);

  return { value, loaded, save, reset };
}
