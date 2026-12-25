// VolumeModule — nudges the media stream volume via react-native-volume-manager
// (community lib; needs a dev build + MODIFY_AUDIO_SETTINGS). Falls back to
// not_available if the native module isn't linked.
const STEP = 0.1;

function manager() {
  // Lazy require so a missing native module degrades to not_available instead of
  // crashing the whole app at import time.
  // eslint-disable-next-line global-require
  const mod = require('react-native-volume-manager');
  return mod.VolumeManager || mod.default || mod;
}

async function nudge(delta) {
  try {
    const VM = manager();
    const current = await VM.getVolume();
    const vol = typeof current === 'number' ? current : (current && current.volume) ?? 0.5;
    const next = Math.max(0, Math.min(1, vol + delta));
    await VM.setVolume(next, { showUI: true, type: 'music' });
    return { status: 'success', volume: Math.round(next * 100) };
  } catch {
    return { status: 'not_available' };
  }
}

export async function up() {
  return nudge(STEP);
}
export async function down() {
  return nudge(-STEP);
}
