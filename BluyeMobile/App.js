import { StatusBar } from 'expo-status-bar';
import { SafeAreaProvider } from 'react-native-safe-area-context';

import AppNavigator from './app/AppNavigator';
import { COLORS } from './app/theme';
import useSettings from './hooks/useSettings';

export default function App() {
  const settings = useSettings();

  return (
    <SafeAreaProvider>
      <StatusBar style="light" backgroundColor={COLORS.background} />
      <AppNavigator settings={settings} />
    </SafeAreaProvider>
  );
}
