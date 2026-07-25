const REQUEST_TIMEOUT_MS = 4000;

function cleanHost(ipAddress) {
  return ipAddress.trim().replace(/^https?:\/\//, '').replace(/\/$/, '');
}

export function getBackendUrl(settings) {
  return `http://${cleanHost(settings.ipAddress)}:${settings.backendPort}`;
}

export function getDashboardUrl(settings) {
  return `http://${cleanHost(settings.ipAddress)}:${settings.dashboardPort}`;
}

export async function getJson(url) {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), REQUEST_TIMEOUT_MS);

  try {
    const response = await fetch(url, { signal: controller.signal });
    if (!response.ok) {
      throw new Error(`Request failed (${response.status})`);
    }
    return await response.json();
  } finally {
    clearTimeout(timer);
  }
}

export async function postJson(url, body) {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), REQUEST_TIMEOUT_MS);

  try {
    const response = await fetch(url, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: body ? JSON.stringify(body) : undefined,
      signal: controller.signal,
    });
    if (!response.ok) {
      throw new Error(`Request failed (${response.status})`);
    }
    // Control endpoints may return an empty body; tolerate that.
    const text = await response.text();
    return text ? JSON.parse(text) : {};
  } finally {
    clearTimeout(timer);
  }
}

export function getHealth(settings) {
  return getJson(`${getBackendUrl(settings)}/health`);
}

export function getDashboardState(settings) {
  return getJson(`${getBackendUrl(settings)}/api/dashboard/state`);
}

export function getNavigationRoute(settings) {
  return getJson(`${getBackendUrl(settings)}/api/navigation/route`);
}

// ---------------------------------------------------------------------------
// Phase 2 endpoints (may not exist on the backend yet). Callers are expected
// to catch failures and degrade gracefully — see the useSystemStats / useLogs
// / useServiceControls hooks.
// ---------------------------------------------------------------------------

export function getSystemStats(settings) {
  return getJson(`${getBackendUrl(settings)}/api/system/stats`);
}

// Which backend capabilities are available. Used to enable/disable controls
// so we never fire a restart/shutdown against an endpoint that doesn't exist.
export function getCapabilities(settings) {
  return getJson(`${getBackendUrl(settings)}/api/system/capabilities`);
}

// source: 'errors' | 'backend' | 'navigation' | 'gemini'
export function getLogs(settings, source) {
  return getJson(`${getBackendUrl(settings)}/api/logs/${source}`);
}

export function restartBackend(settings) {
  return postJson(`${getBackendUrl(settings)}/api/system/restart/backend`);
}

export function restartDashboard(settings) {
  return postJson(`${getBackendUrl(settings)}/api/system/restart/dashboard`);
}

export function shutdownBluye(settings) {
  return postJson(`${getBackendUrl(settings)}/api/system/shutdown`);
}
