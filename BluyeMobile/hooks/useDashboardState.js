import { useCallback, useEffect, useState } from 'react';

import { getDashboardState, getNavigationRoute } from '../services/api';

function navigationFromRoute(route) {
  const active = Boolean(route?.active);
  const firstStep = route?.steps?.[0];
  return {
    status: active ? 'navigating' : 'idle',
    destination: active ? route.destination : '',
    progress: active ? route.progress : 0,
    eta: active ? route.eta : '',
    remaining: active ? route.distance : '',
    current_segment: active ? firstStep?.name || route.destination : '',
  };
}

export default function useDashboardState(settings, intervalMs = 2000) {
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);

  const refresh = useCallback(async () => {
    try {
      const [dashboard, route] = await Promise.all([
        getDashboardState(settings),
        getNavigationRoute(settings),
      ]);
      setData({
        ...dashboard,
        nav_active: Boolean(route?.active),
        navigation: navigationFromRoute(route),
      });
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
