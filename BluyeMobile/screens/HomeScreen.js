import { useState } from 'react';
import { Alert, Linking, Pressable, RefreshControl, StyleSheet, Text, View } from 'react-native';

import { COLORS } from '../app/theme';
import ScreenContainer from '../components/ScreenContainer';
import StatusCard from '../components/StatusCard';
import usePolling from '../hooks/usePolling';
import { getDashboardState, getDashboardUrl, getHealth } from '../services/api';

export default function HomeScreen({ settings }) {
  const [manualRefresh, setManualRefresh] = useState(false);
  const health = usePolling(() => getHealth(settings), 5000, [settings]);
  const dashboard = usePolling(() => getDashboardState(settings), 5000, [settings]);

  const backendOnline = Boolean(health.data) && !health.error;
  const dashboardOnline = Boolean(dashboard.data) && !dashboard.error;
  const dockerOnline = backendOnline && dashboardOnline;

  async function refreshAll() {
    setManualRefresh(true);
    await Promise.all([health.refresh(), dashboard.refresh()]);
    setManualRefresh(false);
  }

  async function openDashboard() {
    const url = getDashboardUrl(settings);
    try {
      await Linking.openURL(url);
    } catch {
      Alert.alert('Could not open dashboard', `Check this address: ${url}`);
    }
  }

  return (
    <ScreenContainer
      refreshControl={<RefreshControl refreshing={manualRefresh} onRefresh={refreshAll} tintColor={COLORS.accent} />}
    >
      <Text style={styles.hero}>🐉 Bluye</Text>
      <Text style={styles.subtitle}>Simple status monitor</Text>

      <StatusCard title="Backend Status" online={backendOnline} note={health.error ? 'Backend unreachable' : null} />
      <StatusCard title="Dashboard Status" online={dashboardOnline} note={dashboard.error ? 'Dashboard state unreachable' : null} />
      <StatusCard title="Docker Status" online={dockerOnline} note="Based on backend and dashboard services" />

      <View style={styles.actions}>
        <Pressable style={styles.primaryButton} onPress={openDashboard}>
          <Text style={styles.primaryText}>Open Dashboard</Text>
        </Pressable>
        <Pressable style={styles.secondaryButton} onPress={refreshAll}>
          <Text style={styles.secondaryText}>Refresh Status</Text>
        </Pressable>
      </View>

      <Text style={styles.address}>Backend: {settings.ipAddress}:{settings.backendPort}</Text>
    </ScreenContainer>
  );
}

const styles = StyleSheet.create({
  hero: { color: COLORS.text, fontSize: 30, fontWeight: '800' },
  subtitle: { color: COLORS.muted, fontSize: 15, marginBottom: 4 },
  actions: { gap: 12, marginTop: 4 },
  primaryButton: { backgroundColor: COLORS.accent, borderRadius: 14, padding: 15, alignItems: 'center' },
  primaryText: { color: COLORS.background, fontWeight: '800', fontSize: 16 },
  secondaryButton: { borderColor: COLORS.accent, borderWidth: 1, borderRadius: 14, padding: 15, alignItems: 'center' },
  secondaryText: { color: COLORS.accent, fontWeight: '700', fontSize: 16 },
  address: { color: COLORS.muted, textAlign: 'center', fontSize: 12 },
});
