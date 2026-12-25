import { useEffect, useState } from 'react';
import { Alert, RefreshControl, StyleSheet, Text, View } from 'react-native';

import { COLORS } from '../app/theme';
import ControlButton from '../components/ControlButton';
import GpsCard from '../components/GpsCard';
import MetricCard from '../components/MetricCard';
import ScreenContainer from '../components/ScreenContainer';
import useLocationTracking from '../hooks/useLocationTracking';
import useServiceControls from '../hooks/useServiceControls';
import useSystemStats from '../hooks/useSystemStats';
import { getPermissionStatus, requestContactPermission } from '../services/android/contacts';
import { onDiagnosticEvents, summarizeDiagnosticEvents } from '../services/diagnostics';

export default function SystemScreen({ settings }) {
  const [manualRefresh, setManualRefresh] = useState(false);
  const [diagnostics, setDiagnostics] = useState([]);
  const { stats, error, refresh } = useSystemStats(settings, 5000);
  const controls = useServiceControls(settings);
  const gps = useLocationTracking(settings);

  useEffect(() => onDiagnosticEvents(setDiagnostics), []);

  async function allowContacts() {
    try {
      const before = await getPermissionStatus();
      const granted = before === 'granted' || (await requestContactPermission());
      Alert.alert(
        granted ? 'Contacts allowed' : 'Contacts not allowed',
        granted
          ? 'Bluye can now look up contact names for call commands.'
          : 'Allow Contacts in Android app settings to call by contact name.'
      );
    } catch {
      Alert.alert('Contacts permission failed', 'Open Android app settings and allow Contacts for BluyeMobile.');
    }
  }

  async function toggleGps() {
    if (gps.isTracking) {
      await gps.stop();
      return;
    }
    const outcome = await gps.start();
    if (!outcome.ok) {
      const backgroundDenied = outcome.status === 'background_denied';
      Alert.alert(
        backgroundDenied ? 'Background location required' : 'Location permission required',
        backgroundDenied
          ? 'Allow Bluye to access location all the time so GPS and phone commands keep working while the phone is locked.'
          : 'Enable location access for Bluye in your phone settings to stream GPS to the Pi.'
      );
    }
  }

  async function refreshAll() {
    setManualRefresh(true);
    await Promise.all([refresh(), controls.probe(), gps.refreshStatus()]);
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

  const recentDiagnostics = diagnostics.slice(-12).reverse();
  const diagnosticSummary = summarizeDiagnosticEvents(diagnostics);

  return (
    <ScreenContainer
      refreshControl={
        <RefreshControl refreshing={manualRefresh} onRefresh={refreshAll} tintColor={COLORS.accent} />
      }
    >
      <View style={styles.headingRow}>
        <Text style={styles.heading}>System</Text>
        <Text style={[styles.connection, { color: error ? COLORS.offline : COLORS.online }]}>
          {error ? 'Offline' : 'Live'}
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
          Native background location streams GPS to the Raspberry Pi while Bluye is backgrounded.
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
        <Text style={styles.sectionTitle}>GPS Diagnostics</Text>
        <Text style={styles.sectionNote}>Last saved events, newest first.</Text>
        <View style={styles.logBox}>
          {recentDiagnostics.length === 0 ? (
            <Text style={styles.logLine}>No GPS diagnostics yet.</Text>
          ) : recentDiagnostics.map((item, index) => (
            <Text key={`${item.ts}-${index}`} style={styles.logLine}>
              {formatEvent(item)}
            </Text>
          ))}
        </View>
      </View>

      <View style={styles.section}>
        <Text style={styles.sectionTitle}>Phone Permissions</Text>
        <Text style={styles.sectionNote}>
          Contact access is required only for calling saved names.
        </Text>
        <ControlButton label="Allow Contacts" onPress={allowContacts} />
      </View>

      <View style={styles.section}>
        <Text style={styles.sectionTitle}>Service Controls</Text>
        <Text style={styles.sectionNote}>
          {controls.available
            ? 'Backend control endpoints detected.'
            : 'Disabled - backend control endpoints are not available yet.'}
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

function formatEvent(item) {
  if (!item) return 'none';
  const time = item?.ts ? item.ts.slice(11, 19) : '--:--:--';
  const state = item?.app_state || 'unknown';
  const suffix = item?.reason || item?.phase || item?.state || '';
  return `${time} ${item?.event || 'EVENT'} [${state}]${suffix ? ` - ${suffix}` : ''}`;
}

const styles = StyleSheet.create({
  headingRow: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center' },
  heading: { color: COLORS.text, fontSize: 24, fontWeight: '800' },
  connection: { fontWeight: '700' },
  subtitle: { color: COLORS.muted, fontSize: 13, marginTop: -6 },
  section: { gap: 12, marginTop: 4 },
  sectionTitle: { color: COLORS.accent, fontSize: 17, fontWeight: '700' },
  sectionNote: { color: COLORS.muted, fontSize: 12 },
  logBox: { backgroundColor: COLORS.card, borderColor: COLORS.border, borderWidth: 1, borderRadius: 8, padding: 10, gap: 6 },
  logLine: { color: COLORS.text, fontSize: 11 },
});
