import { useCallback, useEffect, useState } from 'react';

import { getLogs } from '../services/api';

// The log sources shown on the Logs screen, in display order.
export const LOG_SOURCES = [
  { key: 'errors', title: 'Recent Errors' },
  { key: 'backend', title: 'Backend Logs' },
  { key: 'navigation', title: 'Navigation Logs' },
  { key: 'gemini', title: 'Gemini Logs' },
];

// Normalizes an unknown log response into an array of plain strings.
function normalizeLines(raw) {
  const list = Array.isArray(raw) ? raw : raw?.lines ?? raw?.logs ?? [];
  if (!Array.isArray(list)) return [];

  return list.map((entry) => {
    if (typeof entry === 'string') return entry;
    if (entry && typeof entry === 'object') {
      const time = entry.timestamp ?? entry.time ?? '';
      const level = entry.level ? `[${entry.level}] ` : '';
      const message = entry.message ?? entry.text ?? JSON.stringify(entry);
      return `${time ? `${time} ` : ''}${level}${message}`.trim();
    }
    return String(entry);
  });
}

function emptyState() {
  return LOG_SOURCES.reduce((acc, source) => {
    acc[source.key] = { lines: [], error: null };
    return acc;
  }, {});
}

export default function useLogs(settings) {
  const [logs, setLogs] = useState(emptyState);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);

  const load = useCallback(async () => {
    // Fetch every source independently so one missing endpoint doesn't hide
    // the others. Each source degrades to an error note without crashing.
    const results = await Promise.all(
      LOG_SOURCES.map(async (source) => {
        try {
          const data = await getLogs(settings, source.key);
          return [source.key, { lines: normalizeLines(data), error: null }];
        } catch (requestError) {
          return [source.key, { lines: [], error: requestError }];
        }
      })
    );
    setLogs(Object.fromEntries(results));
  }, [settings]);

  const refresh = useCallback(async () => {
    setRefreshing(true);
    try {
      await load();
    } finally {
      setRefreshing(false);
    }
  }, [load]);

  useEffect(() => {
    let active = true;
    setLoading(true);
    load().finally(() => {
      if (active) setLoading(false);
    });
    return () => {
      active = false;
    };
  }, [load]);

  return { logs, loading, refreshing, refresh };
}
