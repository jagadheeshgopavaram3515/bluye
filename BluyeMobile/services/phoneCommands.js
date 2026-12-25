// phoneCommands — the single dispatcher for Pi -> phone commands.
//
// The Raspberry Pi is the brain: it decides intent and sends a lightweight action
// ({ type:'command', cmd_id, action, ...params }). This router maps the action to
// the right isolated Android module and returns a structured result the Pi speaks.
//
// Modules never call each other; a failure in one becomes a status here, so one
// bad command can never crash the Companion App.
import * as battery from './android/battery';
import * as contacts from './android/contacts';
import * as call from './android/call';
import * as volume from './android/volume';
import * as media from './android/media';

const HANDLERS = {
  // battery
  'battery.status': battery.status,
  // music transport (native — currently not_available) + volume (community lib)
  'music.play': media.play,
  'music.pause': media.pause,
  'music.resume': media.resume,
  'music.stop': media.stop,
  'music.next': media.next,
  'music.previous': media.previous,
  'music.volume_up': volume.up,
  'music.volume_down': volume.down,
  // calls
  'call.dial': call.dial,
  'call.answer': call.answer,
  'call.reject': call.reject,
  'call.end': call.end,
  // contacts
  'contacts.search': contacts.search,
};

// Always resolves to an object with a `status` field. Never throws.
export async function executeCommand(frame) {
  const action = frame && frame.action;
  const handler = HANDLERS[action];
  if (!handler) return { status: 'not_available' };
  try {
    console.log('PHONE_COMMAND_RECEIVED', action);
    if (action === 'call.dial') console.log('CALL_DIAL_RECEIVED');
    const result = await handler(frame);
    return result && typeof result === 'object' ? result : { status: 'error' };
  } catch (e) {
    const msg = String((e && e.message) || e);
    if (/permission|denied/i.test(msg)) return { status: 'permission_denied' };
    return { status: 'error', message: msg };
  }
}

export default executeCommand;
