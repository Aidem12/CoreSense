import { addEventListener, callable, definePlugin, removeEventListener, toaster } from "@decky/api";
import {
  ButtonItem, DropdownItem, PanelSection, PanelSectionRow, SliderField, ToggleField, staticClasses,
} from "@decky/ui";
import { useCallback, useEffect, useRef, useState } from "react";
import { FaFan, FaHome, FaThermometerHalf } from "react-icons/fa";
import type { IconType } from "react-icons";

type Config = {
  low: number; high: number; min_speed: number; max_speed: number; spike: number; outer_angle: number;
};
type Sample = { cpu: number | null; gpu: number | null; rpm: number | null };
type Point = Sample & { time: number };
type OverlayPrefs = { enabled: boolean; position: string; font_size: number; items: Record<string, boolean> };
type Prefs = { auto_start: boolean; overlay: OverlayPrefs };
type State = {
  model: string; settings: Config; sample: Sample; history: Point[];
  wanted: boolean; enabled: boolean; active: boolean; supported: boolean;
  reason: string; error: string; last_stop: string; retry_in: number;
  floor: number | null; command: number | null; tdp: number | null;
  prefs: Prefs; overlay_found: boolean; overlay_active: boolean;
  app: number; has_profile: boolean; profiles: number[]; global_settings: Config;
};
const getState = callable<[], State>("get_state");
const saveSettings = callable<[Config], Config>("save_settings");
const savePreferences = callable<[Prefs], Prefs>("save_preferences");
const setEnabled = callable<[boolean], void>("set_enabled");
const recover = callable<[], boolean>("recover");
const getLog = callable<[], string[]>("get_log");
const setProfile = callable<[boolean], void>("set_profile");
const deleteProfile = callable<[number], void>("delete_profile");
const temperature = (value: number | null) => value == null ? "—" : `${value.toFixed(1)} °C`;
const colors = { cpu: "#67ccff", gpu: "#ffc875" };
const MAX_RPM = 7300;
const EMERGENCY = 5;
// Same curve as py_modules/coresense/control.py.
const CHART_RATIO = 4;
const FLOOR = 2200 * 100 / MAX_RPM;
const outerSlope = (c: Config) => Math.tan(c.outer_angle * Math.PI / 180) * CHART_RATIO;
const curveStart = (c: Config) => c.low - Math.max(0, c.min_speed - FLOOR) / outerSlope(c);
const curveTop = (c: Config) => c.high + (100 - c.max_speed) / outerSlope(c);
function curvePercent(t: number, c: Config) {
  if (t < c.low) return c.min_speed - outerSlope(c) * (c.low - t);
  if (t <= c.high) return c.min_speed + (c.max_speed - c.min_speed) * (t - c.low) / (c.high - c.low);
  return Math.min(100, c.max_speed + outerSlope(c) * (t - c.high));
}
const num = (value: number) => (Math.round(value * 10) / 10).toLocaleString("es");
const sameConfig = (a: Config, b: Config) =>
  (Object.keys(a) as (keyof Config)[]).every(key => a[key] === b[key]);
function appName(appid: number) {
  const store = (window as unknown as { appStore?: { GetAppOverviewByAppID?: (id: number) => { display_name?: string } | null } }).appStore;
  try { return store?.GetAppOverviewByAppID?.(appid)?.display_name || `App ${appid}`; }
  catch { return `App ${appid}`; }
}
const hottest = (sample: Sample) =>
  sample.cpu == null && sample.gpu == null ? null : Math.max(sample.cpu ?? 0, sample.gpu ?? 0);

function CurveChart({ config, temp, rpm }: { config: Config; temp: number | null; rpm: number | null }) {
  // Fixed axes, 4 px per °C and 1 px per %, so the angle on screen is outer_angle.
  const left = 35, right = 95;
  const x = (t: number) => 26 + (Math.min(right, Math.max(left, t)) - left) * CHART_RATIO;
  const y = (percent: number) => 6 + (100 - percent);
  const start = curveStart(config), top = curveTop(config);
  const points = [...(start < config.low ? [[start, FLOOR]] : []), [config.low, config.min_speed],
    [config.high, config.max_speed], ...(top < right ? [[top, 100], [right, 100]] : [[right, curvePercent(right, config)]])];
  const line = points.map(([t, p], i) => `${i ? "L" : "M"}${x(t)},${y(p)}`).join(" ");
  const percent = rpm == null ? null : Math.min(100, rpm * 100 / MAX_RPM);
  return <>
    <svg viewBox="0 0 270 122" width="100%" role="img" aria-label="Curva del ventilador: velocidad según temperatura">
      <text x="0" y="10" fill="currentColor" fontSize="9">100%</text>
      <text x="0" y="108" fill="currentColor" fontSize="9">0%</text>
      <rect x={x(left)} y={y(100)} width={x(start) - x(left)} height={y(0) - y(100)} fill="currentColor" opacity=".07" />
      {x(start) - x(left) > 34 && <text x={x(left) + 3} y="58" fill="currentColor" fontSize="8" opacity=".7">SteamOS</text>}
      <rect x={x(config.low)} y={y(100)} width={x(config.high) - x(config.low)} height={y(0) - y(100)}
        fill="#7bd88f" opacity=".06" />
      <line x1={x(left)} x2={x(right)} y1={y(0)} y2={y(0)} stroke="currentColor" opacity=".3" />
      <path d={line} fill="none" stroke="#7bd88f" strokeWidth="2" />
      {[config.low, config.high].map(t => <g key={t}>
        <line x1={x(t)} x2={x(t)} y1={y(100)} y2={y(0)} stroke="currentColor" opacity=".3" strokeDasharray="2 3" />
        <text x={x(t)} y="119" fill="currentColor" fontSize="9" textAnchor="middle">{t}°</text>
      </g>)}
      {temp != null && percent != null && <circle cx={x(temp)} cy={y(percent)} r="3.5" fill="#fff" />}
    </svg>
    <div style={{ fontSize: 12, opacity: .8 }}>Punto blanco: temperatura y velocidad actuales. Zona verde: tu rango.</div>
  </>;
}

const METRICS: [string, string][] = [
  ["fps", "FPS"], ["fps_low_1", "FPS 1 % bajo"], ["fps_low_01", "FPS 0,1 % bajo"],
  ["fps_graph", "Gráfica de frametime"],
  ["cpu_load", "Uso de CPU"], ["cpu_temp", "Temperatura de CPU"], ["cpu_power", "Energía de CPU"],
  ["cpu_clock", "Frecuencia de CPU"],
  ["gpu_load", "Uso de GPU"], ["gpu_temp", "Temperatura de GPU"], ["gpu_power", "Energía de GPU"],
  ["gpu_clock", "Frecuencia de GPU"],
  ["ram", "RAM"], ["vram", "VRAM"],
  ["battery", "Batería (%)"], ["battery_time", "Tiempo de batería restante"],
  ["battery_power", "Consumo de batería (W)"],
  ["tdp", "Límite TDP"], ["fan", "Ventilador (RPM)"], ["throttling", "Aviso de throttling"],
];
const POSITIONS = [
  { data: "top-left", label: "Arriba (barra completa)" }, { data: "top-center", label: "Arriba al centro" },
  { data: "top-right", label: "Arriba a la derecha" }, { data: "bottom-left", label: "Abajo (barra completa)" },
  { data: "bottom-center", label: "Abajo al centro" }, { data: "bottom-right", label: "Abajo a la derecha" },
];

function History({ points, range }: { points: Point[]; range: Config }) {
  const end = points.at(-1)?.time ?? 0;
  const recent = points.filter(p => p.time >= end - 90 && p.time <= end);
  const values = recent.flatMap(p => [p.cpu, p.gpu]).filter((v): v is number => v !== null);
  if (!values.length) return <div>Esperando lecturas térmicas…</div>;
  const top = Math.ceil(Math.max(range.high + 2, ...values) / 5) * 5;
  const bottom = Math.floor(Math.min(range.low - 5, ...values) / 5) * 5;
  const y = (v: number) => 5 + (top - v) * 69 / (top - bottom);
  const trace = (key: "cpu" | "gpu") => {
    let previous: number | null = null;
    return recent.map(point => {
      const v = point[key];
      if (v === null) { previous = null; return ""; }
      const move = previous === null || point.time - previous > 3 || point.time < previous;
      previous = point.time;
      return `${move ? "M" : "L"}${29 + (90 + point.time - end) * 2.55},${y(v)}`;
    }).join(" ");
  };
  return <>
    <svg viewBox="0 0 265 80" width="100%" role="img" aria-label="Temperaturas de CPU y GPU durante los últimos 90 segundos">
      <text x="0" y="12" fill="currentColor" fontSize="10">{top}°</text>
      <text x="0" y="76" fill="currentColor" fontSize="10">{bottom}°</text>
      <rect x="29" width="231" y={y(range.high)} height={y(range.low) - y(range.high)} fill="currentColor" opacity=".08" />
      <line x1="29" x2="260" y1={y(range.high)} y2={y(range.high)} stroke="currentColor" opacity=".5" strokeDasharray="3 4" />
      <line x1="29" x2="260" y1={y(range.low)} y2={y(range.low)} stroke="currentColor" opacity=".3" strokeDasharray="3 4" />
      {(["cpu", "gpu"] as const).map(k => <path key={k} d={trace(k)} fill="none" stroke={colors[k]} strokeWidth="2" />)}
    </svg>
    <div style={{ fontSize: 13 }}><span style={{color: colors.cpu}}>CPU</span> · <span style={{color: colors.gpu}}>GPU</span> · Rango {range.low}–{range.high} °C</div>
  </>;
}

function controlStatus(state: State) {
  if (state.active) return state.floor
    ? `Activo · curva ${state.floor} RPM (${Math.round(state.floor * 100 / MAX_RPM)} %)`
    : `Activo · bajo ${state.settings.low} °C decide SteamOS`;
  if (state.enabled) return "Iniciando control…";
  if (!state.wanted) return "SteamOS controla el ventilador";
  if (!state.supported) return state.reason;
  if (state.retry_in > 0) return `Reintentando en ${state.retry_in} s`;
  if (state.reason && state.reason !== "Comprobando disponibilidad") return `Esperando: ${state.reason}`;
  return "Activando…";
}

function OverlaySection({ prefs, state, onChange }:
  { prefs: Prefs; state: State; onChange: (next: Prefs) => void }) {
  const [open, setOpen] = useState(false);
  const overlay = prefs.overlay;
  const set = (patch: Partial<OverlayPrefs>) => onChange({ ...prefs, overlay: { ...overlay, ...patch } });
  const count = METRICS.filter(([key]) => overlay.items[key]).length;
  return <PanelSection title="Overlay en pantalla">
    <PanelSectionRow><ToggleField label="Mostrar overlay de CoreSense" checked={overlay.enabled}
      description="Sustituye al overlay de rendimiento de Steam mientras está activo."
      onChange={enabled => set({ enabled })} /></PanelSectionRow>
    {overlay.enabled && !state.overlay_found && <PanelSectionRow>
      No se encontró el overlay de Steam. Funciona solo en modo juego; si no aparece, elige una vez cualquier nivel
      en … → Rendimiento → Nivel del overlay.
    </PanelSectionRow>}
    <PanelSectionRow><DropdownItem label="Posición" rgOptions={POSITIONS} selectedOption={overlay.position}
      onChange={option => set({ position: option.data as string })} /></PanelSectionRow>
    <PanelSectionRow><SliderField label="Tamaño de letra" min={14} max={40} step={1} showValue
      value={overlay.font_size} onChange={font_size => set({ font_size })} /></PanelSectionRow>
    <PanelSectionRow><ButtonItem layout="below" onClick={() => setOpen(!open)}>
      {open ? "Ocultar métricas ▴" : `Métricas (${count} activas) ▾`}
    </ButtonItem></PanelSectionRow>
    {open && METRICS.map(([key, label]) => <PanelSectionRow key={key}>
      <ToggleField label={label} checked={!!overlay.items[key]}
        onChange={value => set({ items: { ...overlay.items, [key]: value } })} />
    </PanelSectionRow>)}
    {open && <PanelSectionRow><div style={{ fontSize: 12, opacity: .8 }}>
      Temperatura, energía y frecuencia se muestran en la fila de su chip, junto a su uso. La VRAM también usa la fila de GPU.
    </div></PanelSectionRow>}
  </PanelSection>;
}

function Panel() {
  const [state, setState] = useState<State | null>(null);
  const [prefs, setPrefs] = useState<Prefs | null>(null);
  const [draft, setDraft] = useState<Config | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [offline, setOffline] = useState(false);
  const [message, setMessage] = useState("");
  const [log, setLog] = useState<string[] | null>(null);
  const reading = useRef(0);
  const acting = useRef(false);
  const mounted = useRef(false);
  const scope = useRef("");
  const refresh = useCallback(async () => {
    const request = ++reading.current;
    try {
      const value = await getState();
      if (mounted.current && request === reading.current) {
        // Another game or a profile switch: the draft belonged to the previous curve.
        const current = `${value.app}:${value.has_profile}`;
        if (scope.current && scope.current !== current) setDraft(null);
        scope.current = current;
        setState(value);
        setPrefs(previous => previous ?? value.prefs);
        setOffline(false);
      }
    } catch {
      if (mounted.current && request === reading.current) setOffline(true);
    }
  }, []);
  useEffect(() => {
    mounted.current = true;
    let cancelled = false;
    let timer: ReturnType<typeof setTimeout>;
    async function poll() {
      if (!acting.current) await refresh();
      if (!cancelled) timer = setTimeout(poll, 1500);
    }
    void poll();
    return () => {
      cancelled = true;
      mounted.current = false;
      ++reading.current;
      clearTimeout(timer);
    };
  }, [refresh]);
  if (!state || !prefs) return <PanelSection title="CoreSense"><PanelSectionRow>
    {offline ? "Sin conexión con el backend. Reintentando…" : "Leyendo sensores…"}
  </PanelSectionRow></PanelSection>;
  const saved = state.settings;
  const config = draft ?? saved;
  const unsaved = !sameConfig(config, saved);
  const invalid = config.high < config.low + 4 || config.max_speed < config.min_speed;
  const toggleDisabled = busy || offline || !state.supported || (!state.wanted && unsaved);

  async function action(fn: () => Promise<void>) {
    if (acting.current) return;
    acting.current = true;
    ++reading.current; // Ignore a poll sent before this action.
    setBusy(true); setError(""); setMessage("");
    try { await fn(); }
    catch (e) { if (mounted.current) setError(e instanceof Error ? e.message : String(e)); }
    finally {
      if (mounted.current) await refresh();
      acting.current = false;
      if (mounted.current) setBusy(false);
    }
  }
  function change<K extends keyof Config>(key: K, value: Config[K]) {
    setDraft(previous => {
      const current = previous ?? saved;
      if (current[key] === value) return previous;
      const next = { ...current, [key]: value };
      return sameConfig(next, saved) ? null : next;
    });
    setMessage("");
  }
  async function updatePrefs(next: Prefs) {
    setPrefs(next);
    try { setPrefs(await savePreferences(next)); }
    catch (e) { setError(e instanceof Error ? e.message : String(e)); }
  }
  const toggle = (value: boolean) => {
    if (!toggleDisabled && value !== state.wanted) void action(() => setEnabled(value));
  };
  return <>
    <PanelSection title={state.model}>
      <PanelSectionRow>CPU {temperature(state.sample.cpu)} · GPU {temperature(state.sample.gpu)}</PanelSectionRow>
      <PanelSectionRow>Ventilador {state.sample.rpm == null ? "—" : `${state.sample.rpm} RPM`}
        {state.tdp != null && ` · TDP ${state.tdp} W`}</PanelSectionRow>
      {offline && <PanelSectionRow>Sin conexión · última lectura</PanelSectionRow>}
    </PanelSection>
    <PanelSection title="Últimos 90 segundos"><PanelSectionRow>
      <History points={state.history} range={state.settings} />
    </PanelSectionRow></PanelSection>
    <PanelSection title="Ventilación">
      <PanelSectionRow><ToggleField label="Control automático" checked={state.wanted} highlightOnFocus
        description={controlStatus(state)} disabled={toggleDisabled} onChange={toggle} /></PanelSectionRow>
      <PanelSectionRow><ToggleField label="Activar al iniciar la consola" checked={prefs.auto_start}
        disabled={!state.supported} onChange={auto_start => void updatePrefs({ ...prefs, auto_start })} /></PanelSectionRow>
      {state.last_stop && <PanelSectionRow><div style={{ fontSize: 13 }}>{state.last_stop}</div></PanelSectionRow>}
      {!state.wanted && unsaved && <PanelSectionRow>Guarda la curva antes de activar el control.</PanelSectionRow>}
      {state.error && <PanelSectionRow>{state.error}</PanelSectionRow>}
      {error && error !== state.error && <PanelSectionRow>{error}</PanelSectionRow>}
    </PanelSection>
    <PanelSection title={state.has_profile ? `Curva de ${appName(state.app)}` : "Curva del ventilador (global)"}>
      {state.app > 0 && <PanelSectionRow><ToggleField label={`Curva propia para ${appName(state.app)}`}
        checked={state.has_profile} disabled={busy || offline}
        description={state.has_profile ? "Se usa mientras este juego esté abierto. Al cerrarlo vuelve la curva global."
          : "Crea una copia de la curva global solo para este juego."}
        onChange={value => void action(() => setProfile(value))} /></PanelSectionRow>}
      <PanelSectionRow><CurveChart config={config} rpm={state.sample.rpm} temp={hottest(state.sample)} /></PanelSectionRow>
      <PanelSectionRow><SliderField label="Temperatura mínima (°C)" min={45} max={80} step={1}
        value={config.low} showValue disabled={busy} onChange={v => change("low", v)} /></PanelSectionRow>
      <PanelSectionRow><SliderField label="Temperatura máxima (°C)" min={50} max={85} step={1}
        value={config.high} showValue disabled={busy} onChange={v => change("high", v)} /></PanelSectionRow>
      <PanelSectionRow><SliderField label="Velocidad en la mínima (%)" min={30} max={90} step={5}
        value={config.min_speed} showValue disabled={busy} onChange={v => change("min_speed", v)} /></PanelSectionRow>
      <PanelSectionRow><SliderField label="Velocidad en la máxima (%)" min={30} max={100} step={5}
        value={config.max_speed} showValue disabled={busy} onChange={v => change("max_speed", v)} /></PanelSectionRow>
      <PanelSectionRow><SliderField label="Ignorar picos de hasta (s)" min={0} max={20} step={1}
        value={config.spike} showValue disabled={busy} onChange={v => change("spike", v)}
        description={`Una subida debe durar este tiempo para acelerar el ventilador (abrir una app, cargar un juego). 0 = sin filtro. Desde ${config.high + EMERGENCY} °C responde al instante.`} /></PanelSectionRow>
      <PanelSectionRow><SliderField label="Inclinación fuera del rango (°)" min={45} max={85} step={5}
        value={config.outer_angle} showValue disabled={busy} onChange={v => change("outer_angle", v)}
        description={`Ángulo de la curva bajo la mínima y sobre la máxima: más grados, más vertical. `
          + `Ahora ${num(outerSlope(config))} % por °C fuera del rango`
          + (invalid ? "." : ` y ${num((config.max_speed - config.min_speed) / (config.high - config.low))} % por °C dentro.`)} /></PanelSectionRow>
      <PanelSectionRow><div style={{ fontSize: 13 }}>{invalid
        ? "La temperatura máxima debe superar a la mínima por al menos 4 °C, y la velocidad máxima no puede ser menor que la mínima."
        : `Sigue la temperatura más alta entre CPU y GPU. `
          + `De ${config.low} a ${config.high} °C sube de ${config.min_speed} % a ${config.max_speed} %. `
          + (config.max_speed < 100 ? `Sobre ${config.high} °C acelera más rápido hasta el 100 % a ${num(curveTop(config))} °C. ` : "")
          + (curveStart(config) < config.low
            ? `Bajo ${config.low} °C baja más rápido hasta el 30 % a ${num(curveStart(config))} °C; más abajo decide SteamOS (puede apagar el ventilador).`
            : `Bajo ${config.low} °C decide SteamOS (puede apagar el ventilador). La parte baja de la curva se nota con una velocidad mínima mayor de 30 %.`)}</div></PanelSectionRow>
      <PanelSectionRow><ButtonItem layout="below" disabled={!unsaved || busy || invalid || offline}
        onClick={() => action(async () => { await saveSettings(config); setDraft(null); setMessage("Curva guardada."); })}>
        Guardar curva
      </ButtonItem></PanelSectionRow>
      {message && <PanelSectionRow>{message}</PanelSectionRow>}
      {state.profiles.filter(id => id !== state.app).map(id => <PanelSectionRow key={id}>
        <ButtonItem layout="below" disabled={busy || offline} onClick={() => action(() => deleteProfile(id))}>
          Borrar perfil de {appName(id)}
        </ButtonItem></PanelSectionRow>)}
    </PanelSection>
    <OverlaySection prefs={prefs} state={state} onChange={next => void updatePrefs(next)} />
    <PanelSection title="Diagnóstico">
      <PanelSectionRow><ButtonItem layout="below" disabled={busy || offline}
        onClick={() => action(async () => { setLog(await getLog()); })}>
        {log ? "Actualizar registro" : "Ver registro del ventilador"}
      </ButtonItem></PanelSectionRow>
      {log && <PanelSectionRow><div style={{ fontSize: 10, whiteSpace: "pre-wrap", wordBreak: "break-all" }}>
        {log.length ? log.slice(-15).join("\n") : "Sin entradas en este arranque."}
      </div></PanelSectionRow>}
      <PanelSectionRow><ButtonItem layout="below" disabled={busy || offline}
        description="Úsalo si el ventilador no responde: detiene CoreSense y vuelve al control de SteamOS."
        onClick={() => action(async () => {
          const done = await recover();
          setMessage(done ? "Control devuelto a SteamOS." : "SteamOS ya tenía el control.");
        })}>
        Devolver el control a SteamOS
      </ButtonItem></PanelSectionRow>
    </PanelSection>
  </>;
}

// Toasts in the style of Decky Battery Alert: white icon on a coloured square.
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
      <Icon size={20} color="#FFFFFF" aria-hidden />
    </div>
  </div>;
}

function curveToast(app: number, previous: number, profile: boolean, low: number, high: number) {
  const range = `${low}–${high} °C`;
  const name = app ? appName(app) : previous ? appName(previous) : "";
  const title = app ? name : "De vuelta al menú";
  const body = app
    ? (profile ? `Usando curva personalizada · ${range}` : `Usando curva global · ${range}`)
    : `${name ? `${name} se cerró. ` : ""}Curva global · ${range}`;
  toaster.toast({
    title: title.length > TITLE_MAX ? `${title.slice(0, TITLE_MAX - 1)}…` : title,
    body: <span style={{ display: "block", whiteSpace: "normal", overflowWrap: "anywhere", lineHeight: 1.3 }}>
      <style>{toastCss}</style>
      {body}
    </span>,
    logo: <Swatch color={app ? (profile ? "#7c4dff" : "#1a9fff") : "#4b5563"} Icon={app ? FaFan : FaHome} />,
    className: toastClass,
    showToast: true,
  });
}

export default definePlugin(() => {
  const listener = addEventListener<[number, number, boolean, number, number]>("curve_changed", curveToast);
  return {
  name: "CoreSense",
  titleView: <div className={staticClasses.Title}>CoreSense</div>,
  content: <Panel />,
  icon: <FaThermometerHalf />,
  onDismount() { removeEventListener("curve_changed", listener); },
  };
});
