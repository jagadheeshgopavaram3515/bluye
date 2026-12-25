import { useCallback, useEffect, useState } from 'react';

import {
  GPS_STATUS,
  getCurrentLocation,
  getGpsStatus,
  isBackgroundLocationRunning,
  requestBackgroundPermission,
  resumeGpsBridge,
  startGpsBridge,
  stopGpsBridge,
} from '../services/locationService';
import { CONNECTION_STATE } from '../services/realtime';
import {
  getPhoneBridgeReadyState,
  onPhoneBridgeState,
  sendPhoneGps,
} from '../services/phoneBridge';
import { diagnosticLog } from '../services/diagnostics';

export default function useLocationTracking(settings) {
  const [gpsStatus, setGpsStatus] = useState(GPS_STATUS.UNKNOWN);
  const [location, setLocation] = useState(null);
  const [isTracking, setIsTracking] = useState(false);
  const [wsState, setWsState] = useState(CONNECTION_STATE.DISABLED);

  const refreshStatus = useCallback(async () => {
    try {
      const [status, running] = await Promise.all([
        getGpsStatus(),
        isBackgroundLocationRunning(),
      ]);
      setGpsStatus(status);
      setIsTracking(!!running);
      return { status, running };
    } catch {
      setGpsStatus(GPS_STATUS.UNKNOWN);
      return { status: GPS_STATUS.UNKNOWN, running: false };
    }
  }, []);

  useEffect(() => {
    let active = true;
    refreshStatus();
    getCurrentLocation()
      .then((current) => {
        if (active && current) setLocation(current);
      })
      .catch(() => {});
    const unsubscribe = onPhoneBridgeState((s) => {
      setWsState(s);
      console.log('WS_STATE', getPhoneBridgeReadyState());
    });
    return () => {
      active = false;
      unsubscribe();
    };
  }, [refreshStatus]);

  const start = useCallback(async () => {
    const status = await requestBackgroundPermission();
    setGpsStatus(status);
    if (status === GPS_STATUS.DENIED || status === GPS_STATUS.BACKGROUND_DENIED || status === GPS_STATUS.DISABLED) {
      return { ok: false, status };
    }

    try {
      await startGpsBridge(settings);
      const current = await getCurrentLocation().catch((error) => {
        diagnosticLog('BACKGROUND_LOCATION_ERROR', {
          phase: 'get_current_location',
          message: String(error?.message || error),
        });
        return null;
      });
      if (current) {
        setLocation(current);
        sendPhoneGps(current);
      }
      setIsTracking(true);
      return { ok: true, status };
    } catch (error) {
      diagnosticLog('BACKGROUND_LOCATION_ERROR', {
        phase: 'start',
        message: String(error?.message || error),
      });
      await refreshStatus();
      return { ok: false, status: GPS_STATUS.DISABLED };
    }
  }, [settings, refreshStatus]);

  const stop = useCallback(async () => {
    await stopGpsBridge();
    setIsTracking(false);
    setWsState(CONNECTION_STATE.DISABLED);
    await refreshStatus();
  }, [refreshStatus]);

  const resume = useCallback(async () => {
    const result = await resumeGpsBridge(settings);
    await refreshStatus();
    return result;
  }, [settings, refreshStatus]);

  return { start, stop, resume, isTracking, gpsStatus, location, wsState, refreshStatus };
}
