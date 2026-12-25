import { StyleSheet, Text, View } from 'react-native';

import { COLORS } from '../app/theme';
import { GPS_STATUS } from '../services/locationService';
import { CONNECTION_STATE } from '../services/realtime';
import InfoRow from './InfoRow';

const STATUS_LABELS = {
  [GPS_STATUS.ENABLED]: { text: 'GPS Enabled', color: COLORS.online },
  [GPS_STATUS.DISABLED]: { text: 'GPS Disabled', color: COLORS.offline },
  [GPS_STATUS.DENIED]: { text: 'Permission Denied', color: COLORS.offline },
  [GPS_STATUS.BACKGROUND_DENIED]: { text: 'Background Denied', color: COLORS.offline },
  [GPS_STATUS.UNKNOWN]: { text: 'Unknown', color: COLORS.muted },
};

const WS_LABELS = {
  [CONNECTION_STATE.OPEN]: { text: 'Streaming to Pi', color: COLORS.online },
  [CONNECTION_STATE.CONNECTING]: { text: 'Connecting…', color: COLORS.accent },
  [CONNECTION_STATE.ERROR]: { text: 'Connection error', color: COLORS.offline },
  [CONNECTION_STATE.CLOSED]: { text: 'Disconnected', color: COLORS.muted },
  [CONNECTION_STATE.DISABLED]: { text: 'Idle', color: COLORS.muted },
};

function fmt(value, digits, suffix = '') {
  if (typeof value !== 'number' || !Number.isFinite(value)) return null;
  return `${value.toFixed(digits)}${suffix}`;
}

export default function GpsCard({ status, location, wsState, isTracking }) {
  const statusLabel = STATUS_LABELS[status] || STATUS_LABELS[GPS_STATUS.UNKNOWN];
  const wsLabel = WS_LABELS[wsState] || WS_LABELS[CONNECTION_STATE.DISABLED];
  const waiting = isTracking && !location;

  return (
    <View style={styles.card}>
      <View style={styles.headerRow}>
        <Text style={styles.title}>GPS Status</Text>
        <Text style={[styles.status, { color: statusLabel.color }]}>
          {statusLabel.text}
        </Text>
      </View>

      {waiting ? (
        <Text style={styles.waiting}>Waiting for GPS…</Text>
      ) : location ? (
        <View>
          <InfoRow label="Latitude" value={fmt(location.latitude, 6)} />
          <InfoRow label="Longitude" value={fmt(location.longitude, 6)} />
          <InfoRow label="Speed" value={fmt(location.speed, 1, ' m/s')} />
          <InfoRow label="Heading" value={fmt(location.heading, 0, '°')} />
          <InfoRow label="Accuracy" value={fmt(location.accuracy, 0, ' m')} />
        </View>
      ) : (
        <Text style={styles.waiting}>Waiting for GPS…</Text>
      )}

      <Text style={[styles.ws, { color: wsLabel.color }]}>● {wsLabel.text}</Text>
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
    gap: 8,
  },
  headerRow: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center' },
  title: { color: COLORS.text, fontSize: 16, fontWeight: '600' },
  status: { fontSize: 15, fontWeight: '700' },
  waiting: { color: COLORS.muted, fontSize: 14, paddingVertical: 12, textAlign: 'center' },
  ws: { fontSize: 12, fontWeight: '600', marginTop: 2 },
});
