import { Focusable } from "@decky/ui";
import { OverlayPrefs, Prefs, State, UpdatePrefs } from "./api";
import { Text, t } from "./i18n";
import { Button, Note, Slider, Switch } from "./ui";

const GROUPS: [Text, [string, Text][]][] = [
  ["Fluidez", [["fps", "FPS"], ["fps_low_1", "1 % bajo"], ["fps_low_01", "0,1 % bajo"], ["fps_graph", "Frametime"]]],
  ["CPU", [["cpu_load", "Uso"], ["cpu_temp", "Temp."], ["cpu_power", "Energía"], ["cpu_clock", "Frecuencia"]]],
  ["GPU", [["gpu_load", "Uso"], ["gpu_temp", "Temp."], ["gpu_power", "Energía"], ["gpu_clock", "Frecuencia"]]],
  ["Memoria", [["ram", "RAM"], ["vram", "VRAM"]]],
  ["Batería", [["battery", "Carga"], ["battery_time", "Tiempo"], ["battery_power", "Consumo"]]],
  ["Sistema", [["tdp", "TDP"], ["fan", "Ventilador"], ["throttling", "Throttling"]]],
];
const POSITIONS: [string, Text][][] = [
  [["top-left", "Arriba, barra completa"], ["top-center", "Arriba al centro"], ["top-right", "Arriba a la derecha"]],
  [["bottom-left", "Abajo, barra completa"], ["bottom-center", "Abajo al centro"], ["bottom-right", "Abajo a la derecha"]],
];
const SAMPLES: [string, string, string][] = [["fps", "60 FPS", "#7bd88f"], ["cpu_load", "CPU 41%", "#67ccff"],
  ["gpu_load", "GPU 78%", "#ffc875"], ["ram", "RAM 7.2", "#fff"], ["battery", "BAT 82%", "#fff"], ["tdp", "15 W", "#fff"]];

/** The console's screen in miniature: the bar moves to the chosen spot. */
function Screen({ overlay, onPick }: { overlay: OverlayPrefs; onPick: (position: string) => void }) {
  const [edge, side] = overlay.position.split("-");
  const place = side === "left" ? { left: 4, right: 4 } : side === "center"
    ? { left: "50%", transform: "translateX(-50%)", maxWidth: "92%" } : { right: 4, maxWidth: "92%" };
  return <div className="cs-screen">
    {POSITIONS.map((row, index) => <Focusable key={index} className="cs-screen-row" flow-children="row">
      {row.map(([key, label]) => <Button key={key} className="cs-spot" label={t(label)} on={key === overlay.position} onPress={() => onPick(key)} />)}
    </Focusable>)}
    <div className="cs-hud" style={{ [edge]: 4, ...place, fontSize: overlay.font_size / 3.4, opacity: overlay.enabled ? 1 : .3 }}>
      {SAMPLES.filter(([key]) => overlay.items[key]).map(([key, text, color]) => <span key={key} style={{ color, marginRight: 6 }}>{text}</span>)}
    </div>
  </div>;
}

export function OverlayView({ prefs, state, onPrefs }: {
  prefs: Prefs; state: State; onPrefs: UpdatePrefs;
}) {
  const overlay = prefs.overlay;
  const set = (patch: Partial<OverlayPrefs>, later?: boolean) =>
    onPrefs(previous => ({ ...previous, overlay: { ...previous.overlay, ...patch } }), later);
  const toggle = (key: string) => onPrefs(previous => ({ ...previous, overlay: {
    ...previous.overlay, items: { ...previous.overlay.items, [key]: !previous.overlay.items[key] } } }));
  return <div className="cs-view">
    <div className="cs-card"><Switch label={t("Overlay en pantalla")} checked={overlay.enabled} detail={t("Sustituye al de Steam")}
      onChange={enabled => set({ enabled })} /></div>
    {overlay.enabled && !state.overlay_found &&
      <Note>{t("No se encontró el overlay de Steam. En modo juego, elige una vez un nivel en Rendimiento.")}</Note>}
    <div className="cs-card">
      <div className="cs-b">{t("Posición")}</div>
      <Screen overlay={overlay} onPick={position => set({ position })} />
      <Slider label={t("Tamaño de letra")} min={14} max={40} value={overlay.font_size} onChange={font_size => set({ font_size }, true)} />
    </div>
    <div className="cs-card">
      <div className="cs-b">{t("Métricas")}</div>
      {GROUPS.map(([group, items]) => <div className="cs-group" key={group}>
        <span className="cs-dim">{t(group)}</span>
        <Focusable className="cs-pills" flow-children="row">{items.map(([key, label]) =>
          <Button key={key} className="cs-pill" role="switch" label={`${t(group)}: ${t(label)}`} on={!!overlay.items[key]}
            onPress={() => toggle(key)}>{t(label)}</Button>)}</Focusable>
      </div>)}
    </div>
  </div>;
}
