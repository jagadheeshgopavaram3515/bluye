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

async function getJson(url) {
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

export function getHealth(settings) {
  return getJson(`${getBackendUrl(settings)}/health`);
}

export function getDashboardState(settings) {
  return getJson(`${getBackendUrl(settings)}/api/dashboard/state`);
}
