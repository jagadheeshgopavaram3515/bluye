// BatteryModule — reports phone battery to Bluye. Uses expo-battery (config
// plugin; needs a dev build, no special permission). Isolated: any failure
// returns a structured status, never throws.
import * as Battery from 'expo-battery';

export async function status() {
  const level = await Battery.getBatteryLevelAsync(); // 0..1, or -1 if unknown
  const state = await Battery.getBatteryStateAsync(); // BatteryState enum
  let powerSave = false;
  try {
    powerSave = await Battery.isLowPowerModeEnabledAsync();
  } catch {
    powerSave = false;
  }
  const charging =
    state === Battery.BatteryState.CHARGING || state === Battery.BatteryState.FULL;
  return {
    status: 'success',
    battery: level >= 0 ? Math.round(level * 100) : null,
    charging,
    power_save: powerSave,
  };
}
