import { ActivityIndicator, Pressable, StyleSheet, Text } from 'react-native';

import { COLORS } from '../app/theme';

// An action button that can be disabled (e.g. when its backend endpoint does
// not exist) and shows a spinner while its action is running. Destructive
// actions render in the offline/red accent.
export default function ControlButton({
  label,
  onPress,
  disabled = false,
  loading = false,
  destructive = false,
}) {
  const isBlocked = disabled || loading;
  const accent = destructive ? COLORS.offline : COLORS.accent;

  return (
    <Pressable
      onPress={onPress}
      disabled={isBlocked}
      style={[
        styles.button,
        { borderColor: accent },
        isBlocked && styles.blocked,
      ]}
    >
      {loading ? (
        <ActivityIndicator color={accent} />
      ) : (
        <Text style={[styles.label, { color: accent }]}>{label}</Text>
      )}
    </Pressable>
  );
}

const styles = StyleSheet.create({
  button: {
    borderWidth: 1,
    borderRadius: 14,
    padding: 15,
    alignItems: 'center',
    justifyContent: 'center',
  },
  blocked: { opacity: 0.4 },
  label: { fontWeight: '800', fontSize: 16 },
});
