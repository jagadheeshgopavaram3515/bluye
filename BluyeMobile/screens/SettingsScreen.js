import { useEffect, useState } from 'react';
import { Alert, Pressable, StyleSheet, Text, TextInput, View } from 'react-native';

import { COLORS } from '../app/theme';
import InfoRow from '../components/InfoRow';
import ScreenContainer from '../components/ScreenContainer';
import { DEFAULT_SETTINGS } from '../storage/settingsStorage';

export default function SettingsScreen({ settings }) {
  const [form, setForm] = useState(settings.value);
  const [saving, setSaving] = useState(false);

  useEffect(() => setForm(settings.value), [settings.value]);

  function update(name, value) {
    setForm((current) => ({ ...current, [name]: value }));
  }

  async function save() {
    if (!form.ipAddress.trim() || !form.backendPort.trim() || !form.dashboardPort.trim()) {
      Alert.alert('Missing settings', 'Please fill in the IP address and both ports.');
      return;
    }

    try {
      setSaving(true);
      await settings.save(form);
      Alert.alert('Saved', 'Bluye connection settings were saved on this phone.');
    } catch {
      Alert.alert('Could not save', 'Please try again.');
    } finally {
      setSaving(false);
    }
  }

  async function resetDefaults() {
    try {
      setSaving(true);
      await settings.reset();
      setForm(DEFAULT_SETTINGS);
      Alert.alert('Defaults restored', 'Bluye connection settings were reset.');
    } catch {
      Alert.alert('Could not reset', 'Please try again.');
    } finally {
      setSaving(false);
    }
  }

  return (
    <ScreenContainer>
      <Text style={styles.heading}>Connection</Text>
      <Text style={styles.help}>Use the PC's local IPv4 address. Phone and PC must be on the same Wi-Fi.</Text>

      <View style={styles.card}>
        <Field label="Bluye IP Address" value={form.ipAddress} onChangeText={(value) => update('ipAddress', value)} placeholder="192.168.29.226" />
        <Field label="Backend Port" value={form.backendPort} onChangeText={(value) => update('backendPort', value)} keyboardType="number-pad" />
        <Field label="Dashboard Port" value={form.dashboardPort} onChangeText={(value) => update('dashboardPort', value)} keyboardType="number-pad" />
        <Field label="Backend WebSocket URL" value={form.wsUrl} onChangeText={(value) => update('wsUrl', value)} placeholder="ws://192.168.29.226:8080/ws/mobile" />
      </View>

      <View style={styles.card}>
        <Text style={styles.sectionTitle}>Navigation</Text>
        <Field label="Navigation API Key" value={form.navApiKey} onChangeText={(value) => update('navApiKey', value)} placeholder="Optional — leave empty if unused" secureTextEntry />
        <Text style={styles.placeholder}>Stored on this phone only. Used for future routing requests.</Text>
      </View>

      <Pressable style={styles.saveButton} onPress={save} disabled={saving}>
        <Text style={styles.saveText}>{saving ? 'Saving…' : 'Save'}</Text>
      </Pressable>

      <Pressable style={styles.resetButton} onPress={resetDefaults} disabled={saving}>
        <Text style={styles.resetText}>Reset Defaults</Text>
      </Pressable>

      <View style={styles.card}>
        <Text style={styles.sectionTitle}>Gemini Status</Text>
        <InfoRow label="Current active key" value="Unknown" />
        <Text style={styles.placeholder}>Placeholder only — key management is not included in V1.1.</Text>
      </View>
    </ScreenContainer>
  );
}

function Field({ label, ...inputProps }) {
  return (
    <View style={styles.field}>
      <Text style={styles.label}>{label}</Text>
      <TextInput
        {...inputProps}
        style={styles.input}
        placeholderTextColor={COLORS.muted}
        autoCapitalize="none"
        autoCorrect={false}
      />
    </View>
  );
}

const styles = StyleSheet.create({
  heading: { color: COLORS.text, fontSize: 24, fontWeight: '800' },
  help: { color: COLORS.muted, lineHeight: 20 },
  card: { backgroundColor: COLORS.card, borderRadius: 16, borderColor: COLORS.border, borderWidth: 1, padding: 16, gap: 14 },
  field: { gap: 7 },
  label: { color: COLORS.text, fontWeight: '600' },
  input: { backgroundColor: COLORS.background, borderColor: COLORS.border, borderWidth: 1, borderRadius: 12, color: COLORS.text, paddingHorizontal: 14, paddingVertical: 12, fontSize: 16 },
  saveButton: { backgroundColor: COLORS.accent, padding: 15, borderRadius: 14, alignItems: 'center' },
  saveText: { color: COLORS.background, fontWeight: '800', fontSize: 16 },
  resetButton: { borderColor: COLORS.accent, borderWidth: 1, padding: 15, borderRadius: 14, alignItems: 'center' },
  resetText: { color: COLORS.accent, fontWeight: '800', fontSize: 16 },
  sectionTitle: { color: COLORS.accent, fontSize: 17, fontWeight: '700' },
  placeholder: { color: COLORS.muted, fontSize: 12 },
});
