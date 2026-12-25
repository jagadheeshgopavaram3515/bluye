import { NativeModules } from 'react-native';

function phoneMedia() {
  return NativeModules.PhoneMedia;
}

async function run(method) {
  try {
    const media = phoneMedia();
    if (!media || typeof media[method] !== 'function') {
      return { status: 'not_available' };
    }
    await media[method]();
    return { status: 'success' };
  } catch (e) {
    return { status: 'error', message: String((e && e.message) || e) };
  }
}

export const play = () => run('play');
export const pause = () => run('pause');
export const resume = () => run('play');
export const stop = () => run('pause');
export const next = () => run('next');
export const previous = () => run('previous');

