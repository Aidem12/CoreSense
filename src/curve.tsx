import { CSSProperties, useState } from "react";
import {
  CEILING, CHART_RATIO, Config, MAX_RPM, MODES, MODE_COLOR, Mode, State, aimOf, appName, deleteProfile, hottest, isOled, modeName,
  sameConfig, saveSettings, setEnabled, setProfile, startOf, steamPercent, topPercent,
} from "./api";
import { Text, percentUnit, t } from "./i18n";
import { Act } from "./status";
import { Button, CHECK, Fold, Icon, Segments, Slider, Switch } from "./ui";

const ICONS: Record<Mode, string> = {
  silent: "M14.5 10.8A6 6 0 0 1 7.2 3.5 6 6 0 1 0 14.5 10.8Z",
  normal: "M2.5 12.5a6.5 6.5 0 0 1 13 0M9 12.5l2.6-4",
  loud: "M2 6.5h8.5a2.2 2.2 0 1 0-2-3M2 9.5h12a2.2 2.2 0 1 1-2 3M2 12.5h5.5",
  beta: "M2 7.5h9.5a2.4 2.4 0 1 0-2.2-3.3M2 11.5h7.5",
  custom: "M3 5h6M13 5h2M3 13h2M9 13h6M11 3v4M7 11v4",
};

const LEFT = 35, RIGHT = 95;
function Chart({ config, state }: { config: Config; state: State }) {
  // 4 px per °C and 1 px per %, so outer_angle is the angle seen on screen.
  const x = (t: number) => 26 + (Math.min(RIGHT, Math.max(LEFT, t)) - LEFT) * CHART_RATIO;
  const y = (percent: number) => 106 - percent;
  const line = (from: number, to: number, f: (t: number) => number) => {
    const points = [];
    for (let t = from; t < to; t += .5) points.push(`${x(t).toFixed(1)},${y(f(t)).toFixed(1)}`);
    return [...points, `${x(to).toFixed(1)},${y(f(to)).toFixed(1)}`].join("L");
  };
  const start = startOf(config), aim = aimOf(config, state.modes), temp = hottest(state.sample);
  const least = (t: number) => steamPercent(t, state);
  const most = (t: number) => Math.max(least(t), topPercent(t, config, state.modes));
  const top = line(start, RIGHT, most);
  const floor = isOled(state) ? `M${line(LEFT, RIGHT, least)}` : `M${x(LEFT)},${y(0)}L${x(55)},${y(0)}L${line(55, RIGHT, least)}`;
  return <svg className="cs-chart" viewBox="0 0 270 121" role="img"
    aria-label={t(config.mode === "custom" ? "Curva del ventilador según la temperatura" : "Margen del ventilador según la temperatura")}>
    <defs><linearGradient id="cs-line" gradientUnits="userSpaceOnUse" x1="26" x2="266">
      <stop offset=".25" stopColor="#4cc2ff" /><stop offset=".5" stopColor="#7bd88f" /><stop offset=".67" stopColor="#ffbe50" /><stop offset=".76" stopColor="#ff5448" />
    </linearGradient></defs>
    {aim != null && <rect x={x(aim) - 6} y={y(100)} width="12" height="100" rx="6" fill={MODE_COLOR[config.mode]} opacity=".2" />}
    <path d={`M${x(start)},${y(0)}L${top}L${x(RIGHT)},${y(0)}Z`} fill="url(#cs-line)" opacity=".16" />
    <path d={floor} fill="none" stroke="#fff" strokeWidth="1.5" strokeDasharray="3 3" opacity=".45" />
    <path d={`M${top}`} fill="none" stroke="url(#cs-line)" strokeWidth="3" strokeLinejoin="round" />
    <text x="0" y="13" fontSize="9" fill="#fff" opacity=".55">100%</text><text x="0" y="106" fontSize="9" fill="#fff" opacity=".55">0%</text>
    {[config.low, config.high].map(t => <g key={t}>
      <circle cx={x(t)} cy={y(most(t))} r="4" fill="#0e141b" stroke="#fff" strokeWidth="2" />
      <text x={x(t)} y="118" fontSize="10" fill="#fff" textAnchor="middle">{t}°</text></g>)}
    {CEILING - config.high >= 5 && <text x={x(CEILING)} y="118" fontSize="10" fill="#ff8a80" textAnchor="middle">{CEILING}°</text>}
    {temp != null && <g className="cs-now" style={{ transform: `translate(${x(temp)}px,${y(Math.min(100, (state.sample.rpm ?? 0) * 100 / MAX_RPM))}px)` }}>
      <circle className="cs-halo" r="9" /><circle r="4.5" fill="#fff" /></g>}
  </svg>;
}

/** Choosing a mode only shows it. It starts working with its button. Each one keeps the
 * user's own values, which can be saved without using it. */
export function CurveView({ state, busy, act }: { state: State; busy: boolean; act: Act }) {
  const saved = state.settings;
  const [mode, setMode] = useState<Mode>(saved.mode);
  const [edits, setEdits] = useState<Partial<Record<Mode, Config>>>({});
  const [open, setOpen] = useState(false);
  const [tuning, setTuning] = useState(false);
  const draft = edits[mode] ?? state.tuned[mode], name = modeName(mode);
  const running = state.wanted && state.supported ? saved.mode : null;
  const values = !sameConfig(draft, state.tuned[mode]);
  const active = running === mode && !values;
  const style = { "--cs-mode": MODE_COLOR[mode] } as CSSProperties;

  function change(patch: Partial<Config>) {
    setEdits(previous => {
      const next = { ...(previous[mode] ?? state.tuned[mode]), ...patch };
      if (patch.low != null) next.high = Math.max(next.high, next.low + 5);
      if (patch.high != null) next.low = Math.min(next.low, next.high - 5);
      if (patch.min_speed != null) next.max_speed = Math.max(next.max_speed, next.min_speed);
      if (patch.max_speed != null) next.min_speed = Math.min(next.min_speed, next.max_speed);
      return { ...previous, [mode]: next };
    });
  }
  const store = async (config: Config, use: boolean) => {
    const done = await saveSettings(config, use);
    setEdits(previous => ({ ...previous, [mode]: done }));
  };
  const activate = () => act(async () => {
    await store(draft, true);
    if (!state.wanted) await setEnabled(true);
  });
  const slider = (key: Exclude<keyof Config, "mode">, label: Text, min: number, max: number, step: number, unit: string) =>
    <Slider label={t(label)} value={draft[key]} min={min} max={max} step={step} unit={unit} disabled={busy}
      onChange={value => change({ [key]: value })} />;

  return <div className="cs-view" style={style}>
    <div className="cs-card">
      <div className="cs-modes"><Segments value={MODES.indexOf(mode)} onChange={index => setMode(MODES[index])}
        items={MODES.map(key => ({
          label: modeName(key),
          content: <div className={key === running ? "cs-mode cs-live" : "cs-mode"} style={{ "--cs-mode": MODE_COLOR[key] } as CSSProperties}>
            <Icon d={ICONS[key]} />{modeName(key)}{key === running && <i className="cs-mark" />}</div>,
        }))} /></div>
      <div className="cs-buttons">{active
        ? <div className="cs-done"><Icon d={CHECK} size={16} />{t("{name} activo", { name })}</div>
        : <Button className="cs-btn cs-go" disabled={busy || !state.supported} onPress={activate}>
          {!state.supported ? t("No disponible") : running === mode ? t("Guardar cambios") : t("Activar {name}", { name })}</Button>}</div>
      <Chart config={draft} state={state} />
    </div>
    <Fold label={t("Personalizar {name}", { name })} open={tuning} onToggle={() => setTuning(!tuning)}>
      <div className="cs-card" style={{ marginTop: 0 }}>
        {slider("low", "Empieza a", 45, 70, 1, "°")}
        {slider("high", "Límite", 50, 75, 1, "°")}
        {mode === "custom" ? <>
          {slider("min_speed", "Giro al empezar", 30, 90, 5, percentUnit())}
          {slider("max_speed", "Giro en el límite", 30, 100, 5, percentUnit())}
          {slider("spike", "Ignorar picos", 0, 20, 1, " s")}
          {slider("outer_angle", "Caída antes de empezar", 45, 85, 5, "°")}
        </> : <>
          {slider("cap", "Giro máximo", 3000, 7000, 100, " RPM")}
          {slider("up", "Rapidez al acelerar", 20, 120, 10, " RPM/s")}
        </>}
        <div className="cs-buttons">
          <Button disabled={busy || (sameConfig(draft, state.defaults[mode]) && !values)}
            onPress={() => act(() => store(state.defaults[mode], false))}>{t("Por defecto")}</Button>
          <Button disabled={busy || !values} onPress={() => act(() => store(draft, false))}>{t("Guardar")}</Button>
        </div>
      </div>
    </Fold>
    {state.app > 0 && <div className="cs-card">
      <Switch label={t("Solo para este juego")} detail={<div className="cs-cut">{appName(state.app)}</div>} checked={state.has_profile}
        disabled={busy} onChange={value => act(() => setProfile(value))} />
    </div>}
    {state.profiles.some(id => id !== state.app) && <Fold label={t("Juegos guardados")} open={open} onToggle={() => setOpen(!open)}>
      <div className="cs-card" style={{ marginTop: 0, paddingTop: 2 }}>
        {state.profiles.filter(id => id !== state.app).map(id => <div key={id} className="cs-buttons" style={{ alignItems: "center" }}>
          <div className="cs-cut cs-b" style={{ flex: 1 }}>{appName(id)}</div>
          <div style={{ width: 76, display: "flex" }}><Button disabled={busy} label={t("Borrar {name}", { name: appName(id) })} onPress={() => act(() => deleteProfile(id))}>{t("Borrar")}</Button></div>
        </div>)}
      </div>
    </Fold>}
  </div>;
}
