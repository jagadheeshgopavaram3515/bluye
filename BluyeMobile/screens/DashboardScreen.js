import { StyleSheet, Text, View } from 'react-native';

import { COLORS } from '../app/theme';
import InfoRow from '../components/InfoRow';
import ScreenContainer from '../components/ScreenContainer';
import usePolling from '../hooks/usePolling';
import { getDashboardState } from '../services/api';

export default function DashboardScreen({ settings }) {
  const { data, error, loading } = usePolling(
    () => getDashboardState(settings),
    2000,
    [settings],
  );
  const navigation = data?.navigation || {};

  return (
    <ScreenContainer>
      <View style={styles.headingRow}>
        <Text style={styles.heading}>Current State</Text>
        <Text style={[styles.connection, { color: error ? COLORS.offline : COLORS.online }]}>
          {error ? '● Offline' : '● Live'}
        </Text>
      </View>

      {loading ? <Text style={styles.loading}>Loading dashboard state…</Text> : null}
      {error ? <Text style={styles.error}>🔴 Backend Offline</Text> : null}

      <View style={styles.stateCard}>
        <Text style={styles.state}>{data?.state || 'idle'}</Text>
        <Text style={styles.hint}>Read-only dashboard view</Text>
      </View>

      <View style={styles.card}>
        <Text style={styles.sectionTitle}>Conversation</Text>
        <InfoRow label="Emotion" value={data?.emotion} />
        <InfoRow label="Assistant" value={data?.assistant_text} />
        <InfoRow label="User" value={data?.user_text} />
        <InfoRow label="Navigation active" value={data?.nav_active} />
      </View>

      <View style={styles.card}>
        <Text style={styles.sectionTitle}>Navigation</Text>
        <InfoRow label="Destination" value={navigation.destination} />
        <InfoRow label="ETA" value={navigation.eta} />
        <InfoRow label="Progress" value={`${navigation.progress ?? 0}%`} />
        <View style={styles.track}>
          <View style={[styles.progress, { width: `${Math.min(100, Math.max(0, navigation.progress || 0))}%` }]} />
        </View>
      </View>
    </ScreenContainer>
  );
}

const styles = StyleSheet.create({
  headingRow: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center' },
  heading: { color: COLORS.text, fontSize: 24, fontWeight: '800' },
  connection: { fontWeight: '700' },
  loading: { color: COLORS.muted },
  error: { color: COLORS.offline, fontSize: 16, fontWeight: '700' },
  stateCard: { backgroundColor: COLORS.accent, borderRadius: 16, padding: 22, alignItems: 'center' },
  state: { color: COLORS.background, fontSize: 28, fontWeight: '900', textTransform: 'uppercase' },
  hint: { color: '#164E63', marginTop: 4 },
  card: { backgroundColor: COLORS.card, borderRadius: 16, borderColor: COLORS.border, borderWidth: 1, padding: 16 },
  sectionTitle: { color: COLORS.accent, fontSize: 17, fontWeight: '700', marginBottom: 6 },
  track: { height: 8, backgroundColor: COLORS.border, borderRadius: 8, overflow: 'hidden', marginTop: 14 },
  progress: { height: '100%', backgroundColor: COLORS.accent, borderRadius: 8 },
});
