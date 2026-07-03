import { StyleSheet, Text, View } from 'react-native';

import { COLORS } from '../app/theme';

export default function InfoRow({ label, value }) {
  const displayValue = value === true ? 'true' : value === false ? 'false' : value;

  return (
    <View style={styles.row}>
      <Text style={styles.label}>{label}</Text>
      <Text style={styles.value}>{displayValue ?? '—'}</Text>
    </View>
  );
}

const styles = StyleSheet.create({
  row: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'flex-start',
    gap: 14,
    paddingVertical: 10,
    borderBottomColor: COLORS.border,
    borderBottomWidth: StyleSheet.hairlineWidth,
  },
  label: { color: COLORS.muted, flex: 1 },
  value: { color: COLORS.text, flex: 1.5, textAlign: 'right' },
});
