// CallModule — outgoing dialing works today via Linking (opens the dialer with
// the number pre-filled). Accepting / rejecting / ending an in-progress call is
// heavily restricted on modern Android and needs a custom native Telecom module
// (see docs/ANDROID_BRIDGE.md) — those report not_available until that lands.
import { Linking } from 'react-native';
import { findContact } from './contacts';

const LOOKS_LIKE_NUMBER = /^[+\d][\d\s-]{4,}$/;

// { action:'call.dial', target:'Mom' | '+9198...' }
export async function dial(frame) {
  const target = (frame && frame.target ? String(frame.target) : '').trim();
  if (!target) return { status: 'success', matched: false };

  let number = LOOKS_LIKE_NUMBER.test(target) ? target.replace(/[\s-]/g, '') : null;
  let name = target;
  if (!number) {
    console.log('CALL_CONTACT_LOOKUP');
    const c = await findContact(target);
    if (c.status !== 'success') {
      console.log('CALL_FAILED', c.status);
      return c; // permission_denied etc.
    }
    if (!c.matched || !c.number) {
      console.log('CALL_FAILED', 'contact_not_found');
      return { status: 'success', matched: false };
    }
    number = c.number;
    name = c.name;
  }

  const url = `tel:${number}`;
  const can = await Linking.canOpenURL(url);
  if (!can) {
    console.log('CALL_FAILED', 'dialer_not_available');
    return { status: 'not_available' };
  }
  await Linking.openURL(url); // opens the dialer (auto-dial needs CALL_PHONE + native)
  console.log('CALL_DIALER_OPENED');
  return { status: 'success', matched: true, name };
}

// In-call control requires native Telecom access — not available in managed / a
// plain dev build without a custom module.
export async function answer() {
  return { status: 'not_available' };
}
export async function reject() {
  return { status: 'not_available' };
}
export async function end() {
  return { status: 'not_available' };
}
