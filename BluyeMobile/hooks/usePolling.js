import { useCallback, useEffect, useRef, useState } from 'react';

export default function usePolling(task, intervalMs, dependencies = []) {
  const taskRef = useRef(task);
  const [data, setData] = useState(null);
  const [error, setError] = useState(null);
  const [loading, setLoading] = useState(true);

  taskRef.current = task;

  const refresh = useCallback(async () => {
    try {
      const result = await taskRef.current();
      setData(result);
      setError(null);
    } catch (requestError) {
      setError(requestError);
    } finally {
      setLoading(false);
    }
  }, dependencies);

  useEffect(() => {
    refresh();
    const timer = setInterval(refresh, intervalMs);
    return () => clearInterval(timer);
  }, [refresh, intervalMs]);

  return { data, error, loading, refresh };
}
