import { StyleSheet, Text, View } from 'react-native';

import { COLORS } from '../app/theme';

const MAX_LINES = 100;

// Renders a titled panel of log lines. Degrades to an "Unavailable" note when
// the source endpoint errored, and an empty note when there are simply no logs.
export default function LogPanel({ title, lines = [], error }) {
  const visible = lines.slice(-MAX_LINES);

  return (
    <View style={styles.card}>
      <View style={styles.headerRow}>
        <Text style={styles.title}>{title}</Text>
        {error ? <Text style={styles.badge}>Unavailable</Text> : null}
      </View>

      {error ? (
        <Text style={styles.note}>Log endpoint not available yet.</Text>
      ) : visible.length === 0 ? (
        <Text style={styles.note}>No recent entries.</Text>
      ) : (
        <View style={styles.logBox}>
          {visible.map((line, index) => (
            <Text key={index} style={styles.line} selectable>
              {line}
            </Text>
          ))}
        </View>
      )}
    </View>
  );
}

const styles = StyleSheet.create({
  card: {
    backgroundColor: COLORS.card,
    borderColor: COLORS.border,
    borderWidth: 1,
    borderRadius: 16,
    padding: 16,
    gap: 10,
  },
  headerRow: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center' },
  title: { color: COLORS.accent, fontSize: 17, fontWeight: '700' },
  badge: { color: COLORS.offline, fontSize: 12, fontWeight: '700' },
  note: { color: COLORS.muted, fontSize: 13 },
  logBox: { backgroundColor: COLORS.background, borderRadius: 12, padding: 12, gap: 4 },
  line: { color: COLORS.text, fontSize: 12, fontFamily: 'monospace' },
});
