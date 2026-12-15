import { callable, definePlugin } from "@decky/api";
import {
  ButtonItem, DropdownItem, PanelSection, PanelSectionRow, SliderField, ToggleField, staticClasses,
} from "@decky/ui";
import { useCallback, useEffect, useRef, useState } from "react";
import { FaThermometerHalf } from "react-icons/fa";

type Config = { low: number; high: number };
type Sample = { cpu: number | null; gpu: number | null; rpm: number | null };
type Point = Sample & { time: number };
type OverlayPrefs = { enabled: boolean; position: string; font_size: number; items: Record<string, boolean> };
type Prefs = { auto_start: boolean; overlay: OverlayPrefs };
type State = {
  model: string; settings: Config; sample: Sample; history: Point[];
  wanted: boolean; enabled: boolean; active: boolean; supported: boolean;
  reason: string; error: string; last_stop: string; retry_in: number;
  floor: number | null; tdp: number | null;
  prefs: Prefs; overlay_found: boolean; overlay_active: boolean;
};
const getState = callable<[], State>("get_state");
const saveSettings = callable<[Config], Config>("save_settings");
const savePreferences = callable<[Prefs], Prefs>("save_preferences");
const setEnabled = callable<[boolean], void>("set_enabled");
const recover = callable<[], boolean>("recover");
const getLog = callable<[], string[]>("get_log");
const temperature = (value: number | null) => value == null ? "—" : `${value.toFixed(1)} °C`;
const colors = { cpu: "#67ccff", gpu: "#ffc875" };

const METRICS: [string, string][] = [
  ["fps", "FPS"], ["fps_graph", "Gráfica de frametime"],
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
  if (state.active) return `Activo · demanda ${state.floor ?? "—"} RPM`;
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
  const refresh = useCallback(async () => {
    const request = ++reading.current;
    try {
      const value = await getState();
      if (mounted.current && request === reading.current) {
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
  const unsaved = config.low !== saved.low || config.high !== saved.high;
  const invalid = config.high < config.low + 4;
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
  function change(key: keyof Config, value: number) {
    setDraft(previous => {
      const current = previous ?? saved;
      if (current[key] === value) return previous;
      const next = { ...current, [key]: value };
      return next.low === saved.low && next.high === saved.high ? null : next;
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
      {!state.wanted && unsaved && <PanelSectionRow>Guarda las temperaturas antes de activar el control.</PanelSectionRow>}
      {state.error && <PanelSectionRow>{state.error}</PanelSectionRow>}
      {error && error !== state.error && <PanelSectionRow>{error}</PanelSectionRow>}
    </PanelSection>
    <PanelSection title="Temperaturas">
      <PanelSectionRow><SliderField label="Mínima (°C)" min={45} max={80} step={1}
        value={config.low} showValue disabled={busy} onChange={v => change("low", v)} /></PanelSectionRow>
      <PanelSectionRow><SliderField label="Máxima (°C)" min={50} max={85} step={1}
        value={config.high} showValue disabled={busy} onChange={v => change("high", v)} /></PanelSectionRow>
      <PanelSectionRow><div style={{ fontSize: 13 }}>{invalid ? "La máxima debe superar a la mínima por al menos 4 °C."
        : `El ventilador busca ${(config.low + config.high) / 2} °C con la menor velocidad posible. `
          + `Bajo ${config.low} °C reduce más rápido; desde ${config.high} °C acelera a fondo.`}</div></PanelSectionRow>
      <PanelSectionRow><ButtonItem layout="below" disabled={!unsaved || busy || invalid || offline}
        onClick={() => action(async () => { await saveSettings(config); setDraft(null); setMessage("Temperaturas guardadas."); })}>
        Guardar temperaturas
      </ButtonItem></PanelSectionRow>
      {message && <PanelSectionRow>{message}</PanelSectionRow>}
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

export default definePlugin(() => ({
  name: "CoreSense",
  titleView: <div className={staticClasses.Title}>CoreSense</div>,
  content: <Panel />,
  icon: <FaThermometerHalf />,
}));
