import { StyleSheet, Text, View } from 'react-native';

import { COLORS } from '../app/theme';

export default function StatusCard({
  title,
  online,
  note,
  onlineText = 'Online',
  offlineText = 'Offline',
}) {
  return (
    <View style={styles.card}>
      <Text style={styles.title}>{title}</Text>
      <Text style={[styles.status, { color: online ? COLORS.online : COLORS.offline }]}>
        {online ? `🟢 ${onlineText}` : `🔴 ${offlineText}`}
      </Text>
      {note ? <Text style={styles.note}>{note}</Text> : null}
    </View>
  );
}

const styles = StyleSheet.create({
  card: {
    backgroundColor: COLORS.card,
    borderColor: COLORS.border,
    borderWidth: 1,
    borderRadius: 16,
    padding: 18,
    gap: 8,
  },
  title: { color: COLORS.text, fontSize: 16, fontWeight: '600' },
  status: { fontSize: 18, fontWeight: '700' },
  note: { color: COLORS.muted, fontSize: 12 },
});
