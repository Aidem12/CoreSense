import { useState } from "react";
import { CHIP_COLOR, Config, Game, MAX_RPM, MODE_COLOR, Point, Prefs, State, UpdatePrefs, appName, exportGames, getGames, getLog, hottest, isOled, modeName, recover, setEnabled } from "./api";
import { Text, said, t } from "./i18n";
import { Button, Fan, Fold, Note, Switch } from "./ui";

export type Act = (fn: () => Promise<unknown>) => void;

function Spark({ points, range }: { points: Point[]; range: Config }) {
  const end = points.at(-1)?.time ?? 0;
  const y = (v: number) => 40 - (Math.min(92, Math.max(40, v)) - 40) / 52 * 38;
  const trace = (key: "cpu" | "gpu") => {
    let previous: number | null = null;
    return points.map(point => {
      const v = point[key], age = end - point.time;
      if (v == null || age > 90 || age < 0) { previous = null; return ""; }
      const move = previous == null || point.time - previous > 3 || point.time < previous;
      previous = point.time;
      return `${move ? "M" : "L"}${(252 - age * 2.8).toFixed(1)},${y(v).toFixed(1)}`;
    }).join("");
  };
  return <svg className="cs-spark" viewBox="0 0 252 42" preserveAspectRatio="none" role="img" aria-label={t("Temperatura de los últimos 90 segundos")}>
    <rect width="252" y={y(range.high)} height={y(range.low) - y(range.high)} fill="#fff" opacity=".07" />
    {(["cpu", "gpu"] as const).map(key => <path key={key} d={trace(key)} fill="none" stroke={CHIP_COLOR[key]} strokeWidth="1.8" />)}
  </svg>;
}

function GameSummary({ game }: { game: Game }) {
  return <div className="cs-game">
    <div className="cs-game-top"><span className="cs-b cs-cut">{appName(game.app)}</span><span>{game.minutes} min</span></div>
    <div className="cs-dim">{t("{mode} · media {average}° · máx. {peak}°", {
      mode: game.mode ? `${modeName(game.mode)} ${game.low}–${game.high}°` : "SteamOS", average: game.average, peak: game.peak })}</div>
    <div className="cs-dim">{t(game.surges === 1 ? "{rpm} RPM · {count} acelerón · a 80° el {share} %" : "{rpm} RPM · {count} acelerones · a 80° el {share} %",
      { rpm: Math.round(game.rpm / 50) * 50, count: game.surges, share: game.ceiling })}</div>
  </div>;
}

function controlStatus(state: State): [string, string] {
  const amber = "#ffbe50", grey = "#8b93a0";
  if (!state.supported) return [grey, said(state.reason)];
  if (!state.wanted) return [grey, t("SteamOS controla el ventilador")];
  if (state.active) {
    if (state.full) return ["#ff5448", t("Enfriando al máximo")];
    const name = modeName(state.settings.mode);
    return state.floor ? [MODE_COLOR[state.settings.mode], name] : ["#4cc2ff", t("{name} · en frío decide SteamOS", { name })];
  }
  if (state.enabled) return [amber, t("Iniciando…")];
  if (state.retry_in > 0) return [amber, t("Reintentando en {seconds} s", { seconds: state.retry_in })];
  if (state.reason && state.reason !== "Comprobando disponibilidad") return [amber, said(state.reason)];
  return [amber, t("Activando…")];
}

export function StatusView({ state, prefs, busy, visible, act, onPrefs }: {
  state: State; prefs: Prefs; busy: boolean; visible: boolean; act: Act; onPrefs: UpdatePrefs;
}) {
  const [open, setOpen] = useState(false);
  const [log, setLog] = useState<string[] | null>(null);
  const [games, setGames] = useState<Game[] | null>(null);
  const [done, setDone] = useState("");
  const { settings, sample } = state;
  const temp = hottest(sample), rpm = sample.rpm ?? 0, percent = Math.min(100, rpm * 100 / MAX_RPM);
  const word: Text = temp == null ? "Sin lectura" : temp < settings.low - 6 ? "Fresco" : temp < settings.low ? "Templado"
    : temp <= settings.high ? "En rango" : temp < 80 ? "Caliente" : "Muy caliente";
  const [color, status] = controlStatus(state);
  const scale = (t: number) => Math.min(1, Math.max(0, (t - 35) / 60));
  return <div className="cs-view">
    <div className="cs-card">
      <div className="cs-top">
        <Fan percent={percent} paused={!visible} label={temp == null ? "—" : `${Math.round(temp)}°`} />
        <div>
          <div className="cs-word">{t(word)}</div>
          <div className="cs-dim cs-sm" style={{ marginTop: 6 }}>{sample.rpm == null ? "—" : percent < 3 ? t("Parado") : `${Math.round(rpm / 50) * 50} RPM`}</div>
          {state.tdp != null && <div className="cs-dim cs-sm">TDP {state.tdp} W</div>}
        </div>
      </div>
      {(["cpu", "gpu"] as const).map(key => <div className="cs-chip" key={key}>
        <span className="cs-b" style={{ color: CHIP_COLOR[key] }}>{key.toUpperCase()}</span>
        <span className="cs-track">
          <u style={{ left: `${scale(settings.low) * 100}%`, width: `${(scale(settings.high) - scale(settings.low)) * 100}%` }} />
          <i style={{ background: CHIP_COLOR[key], transform: `scaleX(${scale(sample[key] ?? 35)})` }} />
        </span>
        <span>{sample[key] == null ? "—" : `${Math.round(sample[key]!)}°`}</span>
      </div>)}
      <Spark points={state.history} range={settings} />
    </div>
    <div className="cs-card">
      <Switch label={t("Control automático")} checked={state.wanted} disabled={busy || !state.supported}
        detail={<><i className="cs-dot" style={{ background: color }} />{status}</>}
        onChange={value => act(() => setEnabled(value))} />
    </div>
    {isOled(state) && state.supported && !state.wanted &&
      <Note>{t("Experimental en OLED. Ajusta cada perfil a tu gusto en Curva.")}</Note>}
    {state.last_stop && <Note>{said(state.last_stop)}</Note>}
    {state.error && <Note bad>{said(state.error)}</Note>}
    <Fold label={t("Más opciones")} open={open} onToggle={() => setOpen(!open)}>
      <div className="cs-card" style={{ marginTop: 0 }}>
        <Switch label={t("Activar al iniciar")} checked={prefs.auto_start} disabled={!state.supported}
          onChange={auto_start => onPrefs(previous => ({ ...previous, auto_start }))} />
        <Switch label={t("Guardar datos de partidas")} checked={prefs.record} detail={t("Temperatura y ventilador")}
          onChange={record => onPrefs(previous => ({ ...previous, record }))} />
        <div className="cs-buttons">
          <Button disabled={busy} onPress={() => games ? setGames(null) : act(async () => { setLog(null); setGames(await getGames()); })}>{t(games ? "Ocultar" : "Partidas")}</Button>
          <Button disabled={busy} onPress={() => log ? setLog(null) : act(async () => { setGames(null); setLog(await getLog()); })}>{t(log ? "Ocultar" : "Registro")}</Button>
        </div>
        {games && <>
          {games.length ? games.map(game => <GameSummary key={game.end} game={game} />)
            : <div className="cs-sm cs-dim" style={{ marginTop: 8 }}>{t(prefs.record ? "Aún no hay partidas. Juega unos minutos y vuelve." : "No hay partidas guardadas.")}</div>}
          {games.length > 0 && <div className="cs-buttons">
            <Button disabled={busy} onPress={() => act(async () => setDone(t("Guardado en {path}", { path: await exportGames() })))}>{t("Guardar en Descargas")}</Button>
          </div>}
        </>}
        {log && <div className="cs-log">{log.length ? log.slice(-15).map(said).join("\n") : t("Sin entradas en este arranque.")}</div>}
        <div className="cs-buttons">
          <Button disabled={busy} onPress={() => act(async () => setDone(t(await recover() ? "Control devuelto a SteamOS." : "SteamOS ya tenía el control.")))}>
            {t("Usar SteamOS")}</Button>
        </div>
        {done && <div className="cs-sm cs-dim" style={{ marginTop: 8, overflowWrap: "anywhere" }}>{done}</div>}
      </div>
    </Fold>
  </div>;
}
