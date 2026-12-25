// NotificationModule (OPTIONAL, disabled by default).
//
// Reading OTHER apps' notifications (WhatsApp / SMS / Telegram, ignoring spam)
// requires an Android NotificationListenerService with the special user-granted
// "Notification access" permission (BIND_NOTIFICATION_LISTENER_SERVICE). There is
// NO Expo/JS API for this — it needs a custom native service (see
// docs/ANDROID_BRIDGE.md).
//
// This stub keeps the feature isolated and OFF until that native service is added.
export const ENABLED = false;

// Whitelist for when the native service is implemented: forward only these.
export const IMPORTANT_PACKAGES = [
  'com.whatsapp',
  'com.google.android.apps.messaging', // SMS
  'org.telegram.messenger',
];

export async function status() {
  return { status: 'not_available' };
}
