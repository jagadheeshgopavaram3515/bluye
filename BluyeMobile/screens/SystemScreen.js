import { useState } from 'react';
import { Alert, RefreshControl, StyleSheet, Text, View } from 'react-native';

import { COLORS } from '../app/theme';
import ControlButton from '../components/ControlButton';
import GpsCard from '../components/GpsCard';
import MetricCard from '../components/MetricCard';
import ScreenContainer from '../components/ScreenContainer';
import useLocationTracking from '../hooks/useLocationTracking';
import useServiceControls from '../hooks/useServiceControls';
import useSystemStats from '../hooks/useSystemStats';

export default function SystemScreen({ settings }) {
  const [manualRefresh, setManualRefresh] = useState(false);
  const { stats, error, refresh } = useSystemStats(settings, 5000);
  const controls = useServiceControls(settings);
  const gps = useLocationTracking(settings);

  async function toggleGps() {
    if (gps.isTracking) {
      await gps.stop();
      return;
    }
    const outcome = await gps.start();
    if (!outcome.ok) {
      Alert.alert(
        'Location permission required',
        'Enable location access for Bluye in your phone settings to stream GPS to the Pi.'
      );
    }
  }

  async function refreshAll() {
    setManualRefresh(true);
    await Promise.all([refresh(), controls.probe()]);
    setManualRefresh(false);
  }

  function confirmAndRun(control) {
    Alert.alert(
      control.label,
      control.destructive
        ? 'This will stop Bluye. Are you sure?'
        : `Run "${control.label}"?`,
      [
        { text: 'Cancel', style: 'cancel' },
        {
          text: 'Confirm',
          style: control.destructive ? 'destructive' : 'default',
          onPress: async () => {
            const outcome = await controls.run(control);
            if (outcome.ok) {
              Alert.alert('Done', `${control.label} requested.`);
            } else {
              Alert.alert('Failed', `Could not run ${control.label}.`);
            }
          },
        },
      ]
    );
  }

  return (
    <ScreenContainer
      refreshControl={
        <RefreshControl refreshing={manualRefresh} onRefresh={refreshAll} tintColor={COLORS.accent} />
      }
    >
      <View style={styles.headingRow}>
        <Text style={styles.heading}>System</Text>
        <Text style={[styles.connection, { color: error ? COLORS.offline : COLORS.online }]}>
          {error ? '● Offline' : '● Live'}
        </Text>
      </View>
      <Text style={styles.subtitle}>Updates every 5 seconds</Text>

      <MetricCard title="CPU Usage" percent={stats?.cpu?.percent ?? null} />
      <MetricCard
        title="RAM Usage"
        percent={stats?.ram?.percent ?? null}
        detail={stats?.ram?.detail}
      />
      <MetricCard title="Uptime" value={stats?.uptime ?? undefined} />
      <MetricCard title="Docker Status" value={stats?.docker ?? undefined} />
      <MetricCard title="Backend Version" value={stats?.version ?? undefined} />

      <View style={styles.section}>
        <Text style={styles.sectionTitle}>GPS Bridge</Text>
        <Text style={styles.sectionNote}>
          Streams phone GPS to the Raspberry Pi. This app does not display maps.
        </Text>
        <GpsCard
          status={gps.gpsStatus}
          location={gps.location}
          wsState={gps.wsState}
          isTracking={gps.isTracking}
        />
        <ControlButton
          label={gps.isTracking ? 'Stop GPS Bridge' : 'Start GPS Bridge'}
          destructive={gps.isTracking}
          onPress={toggleGps}
        />
      </View>

      <View style={styles.section}>
        <Text style={styles.sectionTitle}>Service Controls</Text>
        <Text style={styles.sectionNote}>
          {controls.available
            ? 'Backend control endpoints detected.'
            : 'Disabled — backend control endpoints are not available yet.'}
        </Text>
        {controls.controls.map((control) => (
          <ControlButton
            key={control.key}
            label={control.label}
            destructive={control.destructive}
            disabled={!controls.isEnabled(control)}
            loading={controls.pending === control.key}
            onPress={() => confirmAndRun(control)}
          />
        ))}
      </View>
    </ScreenContainer>
  );
}

const styles = StyleSheet.create({
  headingRow: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center' },
  heading: { color: COLORS.text, fontSize: 24, fontWeight: '800' },
  connection: { fontWeight: '700' },
  subtitle: { color: COLORS.muted, fontSize: 13, marginTop: -6 },
  section: { gap: 12, marginTop: 4 },
  sectionTitle: { color: COLORS.accent, fontSize: 17, fontWeight: '700' },
  sectionNote: { color: COLORS.muted, fontSize: 12 },
});
