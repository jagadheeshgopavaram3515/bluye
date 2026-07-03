import { StyleSheet, Text, View } from 'react-native';

import { COLORS } from '../app/theme';

// A metric card with an optional progress bar. When `percent` is null the
// bar is hidden and the value falls back to `unknownText` ("Unknown").
export default function MetricCard({
  title,
  percent = null,
  value,
  detail,
  unknownText = 'Unknown',
}) {
  const hasPercent = typeof percent === 'number' && Number.isFinite(percent);
  const clamped = hasPercent ? Math.min(100, Math.max(0, percent)) : 0;
  const barColor = clamped >= 90 ? COLORS.offline : COLORS.accent;
  const displayValue =
    value ?? (hasPercent ? `${Math.round(clamped)}%` : unknownText);

  return (
    <View style={styles.card}>
      <View style={styles.headerRow}>
        <Text style={styles.title}>{title}</Text>
        <Text style={[styles.value, !value && !hasPercent && styles.unknown]}>
          {displayValue}
        </Text>
      </View>

      {hasPercent ? (
        <View style={styles.track}>
          <View style={[styles.progress, { width: `${clamped}%`, backgroundColor: barColor }]} />
        </View>
      ) : null}

      {detail ? <Text style={styles.detail}>{detail}</Text> : null}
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
  title: { color: COLORS.text, fontSize: 16, fontWeight: '600' },
  value: { color: COLORS.accent, fontSize: 16, fontWeight: '700' },
  unknown: { color: COLORS.muted },
  track: { height: 8, backgroundColor: COLORS.border, borderRadius: 8, overflow: 'hidden' },
  progress: { height: '100%', borderRadius: 8 },
  detail: { color: COLORS.muted, fontSize: 12 },
});
