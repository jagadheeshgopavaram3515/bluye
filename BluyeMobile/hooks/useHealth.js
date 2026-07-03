import { useCallback, useEffect, useState } from 'react';

import { getHealth } from '../services/api';

export default function useHealth(settings) {
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);

  const refresh = useCallback(async () => {
    try {
      const result = await getHealth(settings);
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
    const timer = setInterval(refresh, 5000);
    return () => clearInterval(timer);
  }, [refresh]);

  return {
    data,
    loading,
    error,
    online: data?.status === 'ok' && !error,
    refresh,
  };
}
