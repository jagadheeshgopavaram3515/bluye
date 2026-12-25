// ContactModule — search contacts + retrieve a phone number. Uses expo-contacts
// (config plugin; needs a dev build + READ_CONTACTS). Permission is requested
// only when a contact is actually needed.
import * as Contacts from 'expo-contacts';

const CONTACT_TIMEOUT_MS = 5000;

function withTimeout(promise, label) {
  let timer = null;
  const timeout = new Promise((_, reject) => {
    timer = setTimeout(() => reject(new Error(`${label}_timeout`)), CONTACT_TIMEOUT_MS);
  });
  return Promise.race([promise, timeout]).finally(() => clearTimeout(timer));
}

export async function getPermissionStatus() {
  const { status } = await Contacts.getPermissionsAsync();
  return status;
}

export async function requestContactPermission() {
  const { status } = await withTimeout(
    Contacts.requestPermissionsAsync(),
    'contacts_permission'
  );
  return status === 'granted';
}

async function ensurePermission() {
  const current = await getPermissionStatus();
  if (current === 'granted') return true;
  if (current === 'denied') return false;
  return requestContactPermission();
}

// Returns { status, matched, name, number } — matched:false when nothing found.
export async function findContact(query) {
  const q = (query || '').trim();
  if (!q) return { status: 'success', matched: false };
  if (!(await ensurePermission())) return { status: 'permission_denied' };
  console.log('CALL_CONTACT_LOOKUP_START');
  const { data } = await withTimeout(
    Contacts.getContactsAsync({
      name: q,
      fields: [Contacts.Fields.Name, Contacts.Fields.PhoneNumbers],
    }),
    'contacts_query'
  );
  console.log('CALL_CONTACT_LOOKUP_DONE', data ? data.length : 0);
  if (!data || data.length === 0) return { status: 'success', matched: false };
  const c = data[0];
  const number =
    c.phoneNumbers && c.phoneNumbers.length ? c.phoneNumbers[0].number : null;
  return { status: 'success', matched: true, name: c.name || q, number };
}

// Command entry point: { action:'contacts.search', query:'Raj' }
export async function search(frame) {
  return findContact(frame && frame.query);
}
