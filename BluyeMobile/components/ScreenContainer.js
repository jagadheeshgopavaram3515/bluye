import { ScrollView, StyleSheet } from 'react-native';

import { COLORS } from '../app/theme';

export default function ScreenContainer({ children, refreshControl }) {
  return (
    <ScrollView
      style={styles.screen}
      contentContainerStyle={styles.content}
      refreshControl={refreshControl}
      keyboardShouldPersistTaps="handled"
    >
      {children}
    </ScrollView>
  );
}

const styles = StyleSheet.create({
  screen: { flex: 1, backgroundColor: COLORS.background },
  content: { padding: 18, paddingBottom: 32, gap: 14 },
});
