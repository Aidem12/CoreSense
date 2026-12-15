import { callable, definePlugin } from "@decky/api";
import { ButtonItem, PanelSection, PanelSectionRow, SliderField, ToggleField, staticClasses } from "@decky/ui";
import { useCallback, useEffect, useRef, useState } from "react";
import { FaThermometerHalf } from "react-icons/fa";

type Config = { target: number; limit: number };
type Sample = { cpu: number | null; gpu: number | null; rpm: number | null };
type Point = Sample & { time: number };
type State = {
  model: string; settings: Config; sample: Sample; history: Point[];
  enabled: boolean; active: boolean; reason: string; error: string; floor: number | null;
};
const getState = callable<[], State>("get_state");
const saveSettings = callable<[Config], Config>("save_settings");
const setEnabled = callable<[boolean], void>("set_enabled");
const temperature = (value: number | null) => value == null ? "—" : `${value.toFixed(1)} °C`;
const colors = { cpu: "#67ccff", gpu: "#ffc875" };

function History({ points, limit }: { points: Point[]; limit: number }) {
  const end = points.at(-1)?.time ?? 0;
  const recent = points.filter(p => p.time >= end - 90 && p.time <= end);
  const values = recent.flatMap(p => [p.cpu, p.gpu]).filter((v): v is number => v !== null);
  if (!values.length) return <div>Esperando lecturas térmicas…</div>;
  const top = Math.ceil(Math.max(limit + 2, ...values) / 5) * 5;
  const bottom = Math.floor(Math.min(limit - 15, ...values) / 5) * 5;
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
      <line x1="29" x2="260" y1={y(limit)} y2={y(limit)} stroke="currentColor" opacity=".5" strokeDasharray="3 4" />
      {(["cpu", "gpu"] as const).map(k => <path key={k} d={trace(k)} fill="none" stroke={colors[k]} strokeWidth="2" />)}
    </svg>
    <div style={{ fontSize: 13 }}><span style={{color: colors.cpu}}>CPU</span> · <span style={{color: colors.gpu}}>GPU</span> · Límite {limit} °C</div>
  </>;
}

function Panel() {
  const [state, setState] = useState<State | null>(null);
  const [draft, setDraft] = useState<Config | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [offline, setOffline] = useState(false);
  const [message, setMessage] = useState("");
  const reading = useRef(0);
  const acting = useRef(false);
  const mounted = useRef(false);
  const refresh = useCallback(async () => {
    const request = ++reading.current;
    try {
      const value = await getState();
      if (mounted.current && request === reading.current) {
        setState(value);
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
  if (!state) return <PanelSection title="Thermal Guardian"><PanelSectionRow>
    {offline ? "Sin conexión con el backend (offline). Reintentando…" : "Leyendo sensores…"}
  </PanelSectionRow></PanelSection>;
  const saved = state.settings;
  const config = draft ?? saved;
  const unsaved = config.target !== saved.target || config.limit !== saved.limit;
  const invalid = config.limit < config.target + 3;
  const mode = state.active ? "Automático adaptable" : state.enabled ? "Iniciando control…" : "Monitorización";
  const blockers: string[] = [];
  if (busy) blockers.push("Hay una operación en curso (busy).");
  if (offline) blockers.push("Sin conexión con el backend (offline). Reintentando…");
  if (!state.enabled && unsaved) blockers.push("Guarda los cambios de temperatura o vuelve a los valores guardados (draft).");
  if (!state.enabled && state.reason !== "") blockers.push(`${state.reason || "Disponibilidad sin confirmar"} (state.reason)`);
  const toggleDisabled = blockers.length > 0;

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
      return next.target === saved.target && next.limit === saved.limit ? null : next;
    });
    setMessage("");
  }
  const toggle = (value: boolean) => {
    if (!toggleDisabled && value !== state.enabled) void action(() => setEnabled(value));
  };
  return <>
    <PanelSection title={state.model}>
      <PanelSectionRow>{offline ? "Sin conexión · última lectura" : mode}</PanelSectionRow>
      <PanelSectionRow>CPU {temperature(state.sample.cpu)} · GPU {temperature(state.sample.gpu)}</PanelSectionRow>
      <PanelSectionRow>Ventilador {state.sample.rpm == null ? "—" : `${state.sample.rpm} RPM`}</PanelSectionRow>
      {state.active && <PanelSectionRow>Demanda adaptable {state.floor} RPM</PanelSectionRow>}
    </PanelSection>
    <PanelSection title="Últimos 90 segundos"><PanelSectionRow>
      <History points={state.history} limit={state.settings.limit} />
    </PanelSectionRow></PanelSection>
    <PanelSection title="Temperaturas">
      <PanelSectionRow><SliderField label="Objetivo (°C)" min={50} max={80} step={1}
        value={config.target} showValue disabled={busy} onChange={v => change("target", v)} /></PanelSectionRow>
      <PanelSectionRow><SliderField label="Máxima deseada (°C)" min={53} max={85} step={1}
        value={config.limit} showValue disabled={busy} onChange={v => change("limit", v)} /></PanelSectionRow>
      <PanelSectionRow>{invalid ? "El límite debe superar al objetivo por al menos 3 °C."
        : `Rango ideal: ${config.target - 3}–${config.target + 2} °C`}</PanelSectionRow>
      <PanelSectionRow><ButtonItem layout="below" disabled={!unsaved || busy || invalid || offline}
        onClick={() => action(async () => { await saveSettings(config); setDraft(null); setMessage("Ajustes guardados."); })}>
        Guardar temperaturas
      </ButtonItem></PanelSectionRow>
    </PanelSection>
    <PanelSection title="Ventilación">
      <PanelSectionRow><ToggleField label="Control automático" checked={state.enabled} highlightOnFocus
        disabled={toggleDisabled} onChange={toggle} /></PanelSectionRow>
      {(toggleDisabled || !state.enabled) && <PanelSectionRow><div aria-live="polite">
        {!offline && !state.enabled && state.reason === "" && <div>Control disponible</div>}
        {blockers.map(reason => <div key={reason}>{reason}</div>)}
      </div></PanelSectionRow>}
      <PanelSectionRow><ButtonItem layout="below" disabled={toggleDisabled}
        onClick={() => toggle(!state.enabled)}>{state.enabled ? "Devolver el control a SteamOS" : "Activar control automático"}</ButtonItem></PanelSectionRow>
      {state.error && <PanelSectionRow>{state.error}</PanelSectionRow>}
      {error && error !== state.error && <PanelSectionRow>{error}</PanelSectionRow>}
      {message && !error && !state.error && <PanelSectionRow>{message}</PanelSectionRow>}
    </PanelSection>
  </>;
}

export default definePlugin(() => ({
  name: "Decky Thermal Guardian",
  titleView: <div className={staticClasses.Title}>Thermal Guardian</div>,
  content: <Panel />,
  icon: <FaThermometerHalf />,
}));
