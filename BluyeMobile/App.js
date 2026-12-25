import { useEffect, useRef } from 'react';
import { AppState } from 'react-native';
import { StatusBar } from 'expo-status-bar';
import { SafeAreaProvider } from 'react-native-safe-area-context';

import AppNavigator from './app/AppNavigator';
import { COLORS } from './app/theme';
import useSettings from './hooks/useSettings';
import { diagnosticLog } from './services/diagnostics';
import { resumeGpsBridge } from './services/locationService';

export default function App() {
  const settings = useSettings();
  const appStateRef = useRef(AppState.currentState);

  useEffect(() => {
    const sub = AppState.addEventListener('change', (next) => {
      const prev = appStateRef.current;
      appStateRef.current = next;
      if (next === 'active') {
        diagnosticLog('APP_ACTIVE', { from: prev });
        resumeGpsBridge(settings.value);
      } else if (prev === 'active') {
        diagnosticLog('APP_BACKGROUND', { to: next });
      }
    });
    return () => sub.remove();
  }, [settings.value]);

  useEffect(() => {
    if (!settings.loaded) return;
    resumeGpsBridge(settings.value);
  }, [settings.loaded, settings.value]);

  return (
    <SafeAreaProvider>
      <StatusBar style="light" backgroundColor={COLORS.background} />
      <AppNavigator settings={settings} />
    </SafeAreaProvider>
  );
}
