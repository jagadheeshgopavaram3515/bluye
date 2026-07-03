import { RefreshControl, StyleSheet, Text, View } from 'react-native';

import { COLORS } from '../app/theme';
import LogPanel from '../components/LogPanel';
import ScreenContainer from '../components/ScreenContainer';
import useLogs, { LOG_SOURCES } from '../hooks/useLogs';

export default function LogsScreen({ settings }) {
  const { logs, loading, refreshing, refresh } = useLogs(settings);

  return (
    <ScreenContainer
      refreshControl={
        <RefreshControl refreshing={refreshing} onRefresh={refresh} tintColor={COLORS.accent} />
      }
    >
      <Text style={styles.heading}>Logs</Text>
      <Text style={styles.subtitle}>Pull down to refresh</Text>

      {loading ? <Text style={styles.loading}>Loading logs…</Text> : null}

      {LOG_SOURCES.map((source) => (
        <LogPanel
          key={source.key}
          title={source.title}
          lines={logs[source.key]?.lines}
          error={logs[source.key]?.error}
        />
      ))}
    </ScreenContainer>
  );
}

const styles = StyleSheet.create({
  heading: { color: COLORS.text, fontSize: 24, fontWeight: '800' },
  subtitle: { color: COLORS.muted, fontSize: 13, marginTop: -6 },
  loading: { color: COLORS.muted },
});
