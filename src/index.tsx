import { addEventListener, definePlugin, removeEventListener, toaster } from "@decky/api";
import { staticClasses, useQuickAccessVisible } from "@decky/ui";
import { CSSProperties, useCallback, useEffect, useRef, useState } from "react";
import { FaFan, FaHome, FaThermometerHalf } from "react-icons/fa";
import type { IconType } from "react-icons";
import { MODE_COLOR, Mode, Prefs, State, UpdatePrefs, appName, getState, heat, hottest, message, modeName, savePreferences } from "./api";
import { CurveView } from "./curve";
import { Text, detectLanguage, said, t } from "./i18n";
import { OverlayView } from "./overlay";
import { StatusView } from "./status";
import { CSS } from "./styles";
import { Note, Segments } from "./ui";

const POLL_MS = 1500;
const POLL_HIDDEN_MS = 15000;
const SAVE_DELAY_MS = 300;
const TABS: Text[] = ["Estado", "Curva", "Overlay"];
let lastTab = 0; // kept while the menu is closed

/** Preferences change on screen at once. Slider steps are saved together when it stops moving. */
function usePrefs(onError: (text: string) => void) {
  const [prefs, setPrefs] = useState<Prefs | null>(null);
  const latest = useRef<Prefs | null>(null);
  const timer = useRef<ReturnType<typeof setTimeout> | undefined>(undefined);
  const pending = useRef<Prefs | null>(null);
  const flush = useCallback(async () => {
    clearTimeout(timer.current);
    const next = pending.current;
    pending.current = null;
    if (!next) return;
    try { await savePreferences(next); }
    catch (e) { onError(message(e)); }
  }, [onError]);
  useEffect(() => () => void flush(), [flush]);
  const load = useCallback((value: Prefs) => {
    if (latest.current) return; // later edits belong to the panel
    latest.current = value;
    setPrefs(value);
  }, []);
  const update: UpdatePrefs = (change, later = false) => {
    if (!latest.current) return;
    const next = change(latest.current); // not from the last render: two quick taps both count
    latest.current = next;
    setPrefs(next);
    pending.current = next;
    clearTimeout(timer.current);
    if (later) timer.current = setTimeout(() => void flush(), SAVE_DELAY_MS);
    else void flush();
  };
  return { prefs, load, update };
}

function Panel() {
  const visible = useQuickAccessVisible();
  const [state, setState] = useState<State | null>(null);
  const [tab, setTab] = useState(lastTab);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [offline, setOffline] = useState(false);
  const { prefs, load, update } = usePrefs(setError);
  const reading = useRef(0);
  const acting = useRef(false);
  const mounted = useRef(false);
  const refresh = useCallback(async () => {
    const request = ++reading.current;
    try {
      const value = await getState();
      if (!mounted.current || request !== reading.current) return;
      setState(value);
      load(value.prefs);
      setOffline(false);
    } catch {
      if (mounted.current && request === reading.current) setOffline(true);
    }
  }, [load]);
  useEffect(() => {
    mounted.current = true;
    let cancelled = false;
    let timer: ReturnType<typeof setTimeout>;
    async function poll() {
      if (!acting.current) await refresh();
      if (!cancelled) timer = setTimeout(poll, visible ? POLL_MS : POLL_HIDDEN_MS);
    }
    void poll();
    return () => {
      cancelled = true;
      mounted.current = false;
      ++reading.current;
      clearTimeout(timer);
    };
  }, [refresh, visible]);

  async function act(fn: () => Promise<unknown>) {
    if (acting.current) return;
    acting.current = true;
    ++reading.current; // Ignore a poll sent before this action.
    setBusy(true); setError("");
    try { await fn(); }
    catch (e) { if (mounted.current) setError(message(e)); }
    finally {
      if (mounted.current) await refresh();
      acting.current = false;
      if (mounted.current) setBusy(false);
    }
  }

  const temp = state && hottest(state.sample);
  const style = temp != null ? { "--cs-heat": heat(temp, state!.settings) } as CSSProperties : undefined;
  return <div className={visible ? "cs" : "cs cs-hidden"} style={style}>
    <style>{CSS}</style>
    {!state || !prefs ? <div className="cs-card cs-dim">{t(offline ? "Sin conexión. Reintentando…" : "Leyendo sensores…")}</div> : <>
      <Segments items={TABS.map(label => ({ label: t(label) }))} value={tab} onChange={index => { lastTab = index; setTab(index); setError(""); }} />
      {offline && <Note>{t("Sin conexión · última lectura")}</Note>}
      {error && error !== state.error && <Note bad>{said(error)}</Note>}
      {tab === 0 && <StatusView state={state} prefs={prefs} busy={busy || offline} visible={visible} act={act} onPrefs={update} />}
      {/* Another game or its own settings: a new key drops the changes made for the previous one. */}
      {tab === 1 && <CurveView key={`${state.app}:${state.has_profile}`} state={state} busy={busy || offline} act={act} />}
      {tab === 2 && <OverlayView prefs={prefs} state={state} onPrefs={update} />}
    </>}
  </div>;
}

// Toasts in the style of Decky Battery Alert: icon on a square of the mode's colour.
const toastClass = "coresense-toast";
const toastCss = `
.${toastClass}, .${toastClass} > div { height: auto !important; max-height: none !important; }
.${toastClass} div:not(.coresense-swatch) {
  white-space: normal !important; text-overflow: clip !important;
  overflow: visible !important; -webkit-line-clamp: unset !important;
}`;
const TITLE_MAX = 28; // Steam toasts cut longer titles

function Swatch({ color, Icon }: { color: string; Icon: IconType }) {
  return <div className="coresense-swatch" style={{
    width: "100%", height: "100%", display: "flex", alignItems: "center", justifyContent: "center",
  }}>
    <div className="coresense-swatch" style={{
      width: 34, height: 34, borderRadius: 6, background: color,
      boxShadow: "inset 0 0 0 1px rgba(255, 255, 255, 0.18)",
      display: "flex", alignItems: "center", justifyContent: "center",
    }}>
      <Icon size={20} color="#0e141b" aria-hidden />
    </div>
  </div>;
}

function curveToast(app: number, previous: number, own: boolean, low: number, high: number, mode: Mode) {
  const using = `${modeName(mode)} · ${low}–${high} °C`;
  const name = app ? appName(app) : previous ? appName(previous) : "";
  const title = app ? name : t("De vuelta al menú");
  const body = app
    ? (own ? t("{using} · solo este juego", { using }) : using)
    : `${name ? t("{name} se cerró. ", { name }) : ""}${using}`;
  toaster.toast({
    title: title.length > TITLE_MAX ? `${title.slice(0, TITLE_MAX - 1)}…` : title,
    body: <span style={{ display: "block", whiteSpace: "normal", overflowWrap: "anywhere", lineHeight: 1.3 }}>
      <style>{toastCss}</style>
      {body}
    </span>,
    logo: <Swatch color={MODE_COLOR[mode]} Icon={app ? FaFan : FaHome} />,
    className: toastClass,
    showToast: true,
  });
}

export default definePlugin(() => {
  void detectLanguage();
  const listener = addEventListener<[number, number, boolean, number, number, Mode]>("curve_changed", curveToast);
  return {
    name: "CoreSense",
    titleView: <div className={staticClasses.Title}>CoreSense</div>,
    content: <Panel />,
    icon: <FaThermometerHalf />,
    onDismount() { removeEventListener("curve_changed", listener); },
  };
});
