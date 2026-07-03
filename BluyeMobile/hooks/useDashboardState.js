import { useCallback, useEffect, useState } from 'react';

import { getDashboardState } from '../services/api';

export default function useDashboardState(settings, intervalMs = 2000) {
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);

  const refresh = useCallback(async () => {
    try {
      const result = await getDashboardState(settings);
      setData(result);
      setError(null);
    } catch (requestError) {
      setData(null);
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
    data,
    loading,
    error,
    online: Boolean(data) && !error,
    refresh,
  };
}
