import { callable } from "@decky/api";
import { Text, t } from "./i18n";

export type Mode = "silent" | "normal" | "loud" | "beta" | "custom";
export type Config = {
  mode: Mode; low: number; high: number;
  min_speed: number; max_speed: number; spike: number; outer_angle: number;
  cap: number; up: number;
};
export type Sample = { cpu: number | null; gpu: number | null; rpm: number | null };
export type Point = Sample & { time: number };
export type OverlayPrefs = { enabled: boolean; position: string; font_size: number; items: Record<string, boolean> };
export type Prefs = { auto_start: boolean; record: boolean; overlay: OverlayPrefs };
export type UpdatePrefs = (change: (prefs: Prefs) => Prefs, later?: boolean) => void;
export type State = {
  model: string; settings: Config; sample: Sample; history: Point[];
  wanted: boolean; enabled: boolean; active: boolean; supported: boolean;
  reason: string; error: string; last_stop: string; retry_in: number;
  floor: number | null; command: number | null; full: boolean; tdp: number | null;
  modes: Record<string, { aim: number }>;
  tuned: Record<Mode, Config>; defaults: Record<Mode, Config>;
  prefs: Prefs; overlay_found: boolean; overlay_active: boolean;
  app: number; has_profile: boolean; profiles: number[];
};
export const getState = callable<[], State>("get_state");
export const saveSettings = callable<[Config, boolean], Config>("save_settings");
export const savePreferences = callable<[Prefs], Prefs>("save_preferences");
export const setEnabled = callable<[boolean], void>("set_enabled");
export const recover = callable<[], boolean>("recover");
export const getLog = callable<[], string[]>("get_log");
export type Game = {
  app: number; end: number; minutes: number; mode: Mode | null; low: number; high: number;
  average: number; peak: number; rpm: number; over: number; ceiling: number; surges: number;
};
export const getGames = callable<[], Game[]>("get_games");
export const exportGames = callable<[], string>("export_games");
export const setProfile = callable<[boolean], void>("set_profile");
export const deleteProfile = callable<[number], void>("delete_profile");

export const MAX_RPM = 7300;
export const CEILING = 80;
export const MODES: Mode[] = ["silent", "normal", "loud", "beta", "custom"];
const MODE_NAME: Record<Mode, Text> = {
  silent: "Silencioso", normal: "Normal", loud: "Ruidoso", beta: "Fuerte", custom: "Propia",
};
export const modeName = (mode: Mode) => t(MODE_NAME[mode]);
export const MODE_COLOR: Record<Mode, string> = {
  silent: "#67b7ff", normal: "#5fd39a", loud: "#ffb04d", beta: "#ff8f7a", custom: "#b69cff",
};
export const CHIP_COLOR = { cpu: "#67ccff", gpu: "#ffc875" };

// Same shapes as py_modules/coresense/control.py; only to draw them.
const MIN_RPM = 2200;
const FLOOR = MIN_RPM * 100 / MAX_RPM;
export const CHART_RATIO = 4;
const slope = (c: Config) => Math.tan(c.outer_angle * Math.PI / 180) * CHART_RATIO;
export const isOled = (state: State) => state.model.includes("OLED");
/** SteamOS's own curve (Valve's profile), in %: the least the fan does at each temperature.
 * On OLED it also follows the power, taken here at its limit. */
export function steamPercent(t: number, state: State) {
  const rpm = isOled(state) ? .762 * t * t - 26.7 * t + 1257 + Math.max(0, 225 * (state.tdp ?? 15) - 1575)
    : t < 55 ? 0 : 2.286 * t * t - 188.6 * t + 5457;
  return t > 90 ? 100 : Math.min(100, rpm * 100 / MAX_RPM);
}
export const aimOf = (c: Config, modes: State["modes"]) =>
  modes[c.mode] ? c.low + modes[c.mode].aim * (c.high - c.low) : null;
export const startOf = (c: Config) =>
  c.mode === "custom" ? c.low - Math.max(0, c.min_speed - FLOOR) / slope(c) : c.low;
/** The custom curve, or the most an adaptive mode may ask for, in %. */
export function topPercent(t: number, c: Config, modes: State["modes"]) {
  const mode = modes[c.mode];
  if (!mode) {
    if (t < c.low) return Math.max(FLOOR, c.min_speed - slope(c) * (c.low - t));
    if (t <= c.high) return Math.max(FLOOR, c.min_speed + (c.max_speed - c.min_speed) * (t - c.low) / (c.high - c.low));
    return Math.min(100, c.max_speed + (100 - c.max_speed) * (t - c.high) / (CEILING - c.high));
  }
  const cap = c.cap * 100 / MAX_RPM, aim = c.low + mode.aim * (c.high - c.low);
  if (t < aim) return FLOOR + (cap - FLOOR) * Math.max(0, t - c.low) / (aim - c.low);
  if (t <= c.high) return cap;
  const room = CEILING - c.high, bend = 1 + Math.min(1, (room - 5) / 5) / 2;
  return cap + (100 - cap) * Math.min(1, (t - c.high) / room) ** bend;
}

export const sameConfig = (a: Config, b: Config) =>
  (Object.keys(a) as (keyof Config)[]).every(key => a[key] === b[key]);
export const hottest = (sample: Sample) =>
  sample.cpu == null && sample.gpu == null ? null : Math.max(sample.cpu ?? 0, sample.gpu ?? 0);
export const message = (e: unknown) => e instanceof Error ? e.message : String(e);

export function appName(appid: number) {
  const store = (window as unknown as { appStore?: { GetAppOverviewByAppID?: (id: number) => { display_name?: string } | null } }).appStore;
  try { return store?.GetAppOverviewByAppID?.(appid)?.display_name || `App ${appid}`; }
  catch { return `App ${appid}`; }
}

/** Colour of a temperature inside the user's range: blue, green, amber, red. */
export function heat(t: number, c: { low: number; high: number }) {
  const stops: [number, number[]][] = [[c.low - 12, [76, 194, 255]], [c.low, [70, 214, 178]],
    [(c.low + c.high) / 2, [123, 216, 143]], [c.high, [255, 190, 80]], [CEILING + 2, [255, 84, 72]]];
  let i = 1;
  while (i < stops.length - 1 && t > stops[i][0]) i++;
  const [from, a] = stops[i - 1], [to, b] = stops[i];
  const f = Math.min(1, Math.max(0, (t - from) / (to - from)));
  return `rgb(${a.map((v, k) => Math.round(v + (b[k] - v) * f)).join(",")})`;
}
