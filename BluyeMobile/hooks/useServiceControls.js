import { useCallback, useEffect, useState } from 'react';

import {
  getCapabilities,
  restartBackend,
  restartDashboard,
  shutdownBluye,
} from '../services/api';

// Control definitions. `capabilityKey` is the flag looked up in the backend's
// /api/system/capabilities response to decide whether the button is enabled.
export const CONTROLS = [
  {
    key: 'restartBackend',
    label: 'Restart Backend',
    capabilityKey: 'restart_backend',
    action: restartBackend,
    destructive: false,
  },
  {
    key: 'restartDashboard',
    label: 'Restart Dashboard',
    capabilityKey: 'restart_dashboard',
    action: restartDashboard,
    destructive: false,
  },
  {
    key: 'shutdown',
    label: 'Shutdown Bluye',
    capabilityKey: 'shutdown',
    action: shutdownBluye,
    destructive: true,
  },
];

export default function useServiceControls(settings) {
  // null = unknown/not probed, {} = capability map from backend.
  const [capabilities, setCapabilities] = useState(null);
  const [available, setAvailable] = useState(false);
  const [pending, setPending] = useState(null); // key of the running action

  const probe = useCallback(async () => {
    try {
      const result = await getCapabilities(settings);
      setCapabilities(result || {});
      setAvailable(true);
    } catch {
      // No capabilities endpoint -> controls don't exist -> keep disabled.
      setCapabilities(null);
      setAvailable(false);
    }
  }, [settings]);

  useEffect(() => {
    probe();
  }, [probe]);

  // A control is enabled only when the backend advertised its capability.
  const isEnabled = useCallback(
    (control) => {
      if (!available || !capabilities) return false;
      // If the map omits the specific flag, fall back to a generic `controls`
      // flag; default to disabled when nothing is advertised.
      const specific = capabilities[control.capabilityKey];
      if (typeof specific === 'boolean') return specific;
      return capabilities.controls === true;
    },
    [available, capabilities]
  );

  // Runs a control action. Returns { ok } / { ok:false, error } — never throws.
  const run = useCallback(
    async (control) => {
      setPending(control.key);
      try {
        const result = await control.action(settings);
        return { ok: true, result };
      } catch (error) {
        return { ok: false, error };
      } finally {
        setPending(null);
      }
    },
    [settings]
  );

  return { controls: CONTROLS, available, isEnabled, run, pending, probe };
}
