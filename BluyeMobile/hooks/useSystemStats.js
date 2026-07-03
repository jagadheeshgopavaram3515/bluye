import { useCallback, useEffect, useState } from 'react';

import { getSystemStats } from '../services/api';

// Reads a numeric percentage from several possible field names, clamped 0-100.
function readPercent(source, keys) {
  for (const key of keys) {
    const value = source?.[key];
    if (typeof value === 'number' && Number.isFinite(value)) {
      return Math.min(100, Math.max(0, value));
    }
  }
  return null;
}

// Accepts uptime as a preformatted string or a number of seconds.
function readUptime(raw) {
  if (typeof raw === 'string' && raw.trim()) return raw.trim();
  if (typeof raw === 'number' && Number.isFinite(raw)) {
    const total = Math.max(0, Math.floor(raw));
    const days = Math.floor(total / 86400);
    const hours = Math.floor((total % 86400) / 3600);
    const minutes = Math.floor((total % 3600) / 60);
    const parts = [];
    if (days) parts.push(`${days}d`);
    if (hours || days) parts.push(`${hours}h`);
    parts.push(`${minutes}m`);
    return parts.join(' ');
  }
  return null;
}

// Normalizes an unknown backend response into a stable shape. Any missing
// field becomes null so the UI can render "Unknown" without crashing.
function normalize(raw) {
  if (!raw || typeof raw !== 'object') {
    return { cpu: null, ram: null, uptime: null, docker: null, version: null };
  }

  const cpuPercent =
    readPercent(raw.cpu, ['percent', 'usage', 'used']) ??
    readPercent(raw, ['cpu', 'cpu_percent', 'cpuUsage']);
  const ramPercent =
    readPercent(raw.ram ?? raw.memory, ['percent', 'usage', 'used']) ??
    readPercent(raw, ['ram', 'ram_percent', 'memory_percent']);

  const ramSource = raw.ram ?? raw.memory ?? {};
  const usedMb = ramSource.used_mb ?? ramSource.usedMb;
  const totalMb = ramSource.total_mb ?? ramSource.totalMb;
  const ramDetail =
    typeof usedMb === 'number' && typeof totalMb === 'number'
      ? `${Math.round(usedMb)} / ${Math.round(totalMb)} MB`
      : null;

  const dockerRaw = raw.docker ?? raw.docker_status ?? raw.dockerStatus;
  const docker =
    typeof dockerRaw === 'string'
      ? dockerRaw
      : dockerRaw?.status ?? dockerRaw?.state ?? null;

  const version =
    raw.version ?? raw.backend_version ?? raw.backendVersion ?? null;

  return {
    cpu: cpuPercent === null ? null : { percent: cpuPercent },
    ram: ramPercent === null ? null : { percent: ramPercent, detail: ramDetail },
    uptime: readUptime(raw.uptime ?? raw.uptime_seconds),
    docker,
    version,
  };
}

export default function useSystemStats(settings, intervalMs = 5000) {
  const [stats, setStats] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);

  const refresh = useCallback(async () => {
    try {
      const result = await getSystemStats(settings);
      setStats(normalize(result));
      setError(null);
    } catch (requestError) {
      // Endpoint may not exist yet — keep last known stats null and surface
      // the error so the screen renders "Unknown" instead of crashing.
      setStats(null);
      setError(requestError);
    } finally {
      setLoading(false);
    }
  }, [settings]);

  useEffect(() => {
    refresh();
    const timer = setInterval(refresh, intervalMs);
    return () => clearInterval(timer);
  }, [refresh, intervalMs]);

  return {
    stats,
    loading,
    error,
    online: Boolean(stats) && !error,
    refresh,
  };
}
