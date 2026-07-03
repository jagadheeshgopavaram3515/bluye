// Notification service — architecture scaffold only (Phase 2, Feature 3).
//
// There is intentionally NO backend integration and NO hard dependency on a
// native notifications library (e.g. expo-notifications is not installed yet).
// This module defines the shape the rest of the app will code against so that
// wiring a real provider later is a drop-in change.
//
// To go live later:
//   1. `npx expo install expo-notifications`
//   2. Implement a provider matching the NotificationProvider contract below
//      (see expoProvider stub) and pass it to configureNotifications().
//   3. Call requestPermissions() from app startup once the user opts in.

/**
 * @typedef {Object} NotificationPayload
 * @property {string} title
 * @property {string} body
 * @property {Object} [data]      Arbitrary payload delivered with the notification.
 * @property {string} [channelId] Android channel; defaults to 'bluye-default'.
 */

/**
 * @typedef {Object} NotificationProvider
 * @property {() => Promise<boolean>} requestPermissions
 * @property {(payload: NotificationPayload) => Promise<void>} present
 * @property {() => Promise<void>} [dismissAll]
 */

export const CHANNELS = {
  DEFAULT: 'bluye-default',
  ALERTS: 'bluye-alerts', // system alerts: high CPU/RAM, service down, etc.
  LOGS: 'bluye-logs', // surfaced backend/navigation/gemini errors
};

// A safe no-op provider so calls never crash before a real provider is wired.
// It records the last payload for debugging / tests.
const noopProvider = {
  lastPayload: null,
  async requestPermissions() {
    return false;
  },
  async present(payload) {
    this.lastPayload = payload;
    if (__DEV__) {
      console.log('[notifications:noop] would present', payload);
    }
  },
  async dismissAll() {},
};

let provider = noopProvider;
let permissionGranted = false;
const listeners = new Set();

/**
 * Swap in a real provider (e.g. an expo-notifications adapter). Passing nothing
 * resets back to the safe no-op provider.
 * @param {NotificationProvider} [nextProvider]
 */
export function configureNotifications(nextProvider) {
  provider = nextProvider || noopProvider;
}

export function isConfigured() {
  return provider !== noopProvider;
}

export function hasPermission() {
  return permissionGranted;
}

export async function requestPermissions() {
  permissionGranted = await provider.requestPermissions();
  return permissionGranted;
}

/**
 * Present a notification through the active provider. Fails soft — a provider
 * error is logged, never thrown, so notification failures can't break the UI.
 * @param {NotificationPayload} payload
 */
export async function notify(payload) {
  const normalized = { channelId: CHANNELS.DEFAULT, ...payload };
  try {
    await provider.present(normalized);
    listeners.forEach((listener) => listener(normalized));
  } catch (error) {
    if (__DEV__) {
      console.warn('[notifications] present failed', error);
    }
  }
}

export async function dismissAll() {
  if (provider.dismissAll) {
    await provider.dismissAll();
  }
}

/**
 * Subscribe to notifications presented through this service (useful for an
 * in-app notification center later). Returns an unsubscribe function.
 * @param {(payload: NotificationPayload) => void} listener
 */
export function subscribe(listener) {
  listeners.add(listener);
  return () => listeners.delete(listener);
}

// Reference stub for the future expo-notifications adapter. Not wired up and
// not imported anywhere — kept here so the integration contract is documented.
//
// export function createExpoProvider(Notifications) {
//   return {
//     async requestPermissions() {
//       const { status } = await Notifications.requestPermissionsAsync();
//       return status === 'granted';
//     },
//     async present({ title, body, data }) {
//       await Notifications.scheduleNotificationAsync({
//         content: { title, body, data },
//         trigger: null,
//       });
//     },
//     async dismissAll() {
//       await Notifications.dismissAllNotificationsAsync();
//     },
//   };
// }

export default {
  CHANNELS,
  configureNotifications,
  isConfigured,
  hasPermission,
  requestPermissions,
  notify,
  dismissAll,
  subscribe,
};
