import { Focusable, GamepadEvent } from "@decky/ui";
import { PointerEvent, ReactNode, useEffect, useRef } from "react";
import { t } from "./i18n";

const DIR_LEFT = 11;
const DIR_RIGHT = 12;
const cx = (...names: (string | false | undefined)[]) => names.filter(Boolean).join(" ");

export function Button({ className = "cs-btn", on, disabled, label, role, onPress, children }: {
  className?: string; on?: boolean; disabled?: boolean; label?: string; role?: string;
  onPress: () => void; children?: ReactNode;
}) {
  return <Focusable noFocusRing className={cx(className, on && "cs-on", disabled && "cs-off")} focusClassName="cs-focus"
    onActivate={() => { if (!disabled) onPress(); }} role={role ?? "button"} aria-label={label}
    aria-disabled={disabled} aria-checked={role === "switch" ? !!on : undefined}>
    {children}
  </Focusable>;
}

export function Switch({ label, detail, checked, disabled, onChange }: {
  label: string; detail?: ReactNode; checked: boolean; disabled?: boolean; onChange: (value: boolean) => void;
}) {
  return <Button className="cs-switch" role="switch" label={label} on={checked} disabled={disabled}
    onPress={() => onChange(!checked)}>
    <div><div className="cs-b">{label}</div>{detail && <div className="cs-dim cs-sm">{detail}</div>}</div>
    <div className="cs-knob" />
  </Button>;
}

export function Segments({ items, value, onChange, children }: {
  items: { label: string; className?: string; content?: ReactNode }[];
  value: number; onChange: (index: number) => void; children?: ReactNode;
}) {
  return <Focusable className="cs-seg" flow-children="row">
    <div className="cs-thumb" style={{ width: `calc((100% - 4px) / ${items.length})`, transform: `translateX(${value * 100}%)` }} />
    {items.map((item, index) => <Button key={item.label} className={cx("cs-seg-item", item.className)} on={index === value}
      label={item.label} onPress={() => onChange(index)}>{item.content ?? item.label}</Button>)}
    {children}
  </Focusable>;
}

/** Left/right change it with the controller; it can also be dragged. */
export function Slider({ label, value, min, max, step = 1, unit = "", disabled, onChange }: {
  label: string; value: number; min: number; max: number; step?: number; unit?: string; disabled?: boolean;
  onChange: (value: number) => void;
}) {
  const dragging = useRef(false);
  const set = (next: number) => {
    const rounded = Math.min(max, Math.max(min, min + Math.round((next - min) / step) * step));
    if (!disabled && rounded !== value) onChange(rounded);
  };
  const drag = (event: PointerEvent<HTMLDivElement>) => {
    const box = event.currentTarget.getBoundingClientRect();
    if (dragging.current && box.width) set(min + (event.clientX - box.left) / box.width * (max - min));
  };
  const sideways = (event: GamepadEvent) => {
    const button = event.detail.button;
    if (button !== DIR_LEFT && button !== DIR_RIGHT) return;
    set(value + (button === DIR_LEFT ? -step : step));
    event.preventDefault();
    event.stopPropagation();
  };
  const at = `${(value - min) / (max - min) * 100}%`;
  return <Focusable noFocusRing className={cx("cs-slider", disabled && "cs-off")} focusClassName="cs-focus"
    onGamepadDirection={sideways} role="slider" aria-label={label} aria-valuenow={value} aria-valuemin={min} aria-valuemax={max}>
    <div><span>{label}</span><span className="cs-b">{value}{unit}</span></div>
    <div className="cs-rail" onPointerMove={drag}
      onPointerDown={event => { dragging.current = true; event.currentTarget.setPointerCapture?.(event.pointerId); drag(event); }}
      onPointerUp={() => { dragging.current = false; }} onPointerCancel={() => { dragging.current = false; }}>
      <i style={{ width: at }} /><b style={{ left: at }} />
    </div>
  </Focusable>;
}

export function Fold({ label, open, onToggle, children }: {
  label: string; open: boolean; onToggle: () => void; children: ReactNode;
}) {
  return <>
    <Button className={cx("cs-more", open && "cs-open")} label={label} onPress={onToggle}>
      <span>{label}</span>
      <svg width="16" height="16" viewBox="0 0 16 16"><path d="m4 6 4 4 4-4" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" /></svg>
    </Button>
    {open && <div className="cs-view">{children}</div>}
  </>;
}

export const Note = ({ bad, children }: { bad?: boolean; children: ReactNode }) =>
  <div className={cx("cs-note", bad && "cs-bad")}><div>{children}</div></div>;

export const Icon = ({ d, size = 18 }: { d: string; size?: number }) =>
  <svg width={size} height={size} viewBox="0 0 18 18" fill="none" stroke="currentColor" strokeWidth="1.8"
    strokeLinecap="round" strokeLinejoin="round" aria-hidden><path d={d} /></svg>;
export const CHECK = "M3.5 9.5l3.5 3.5 7.5-8";

/** Temperature inside a ring that fills with the share of the fan's maximum and takes the
 * colour of the temperature. The inner strokes turn faster the more RPM it has. */
export function Fan({ percent, paused, label }: { percent: number; paused: boolean; label: string }) {
  const strokes = useRef<SVGGElement>(null);
  const spin = useRef<Animation | null>(null);
  useEffect(() => {
    if (window.matchMedia?.("(prefers-reduced-motion: reduce)").matches) return;
    spin.current = strokes.current?.animate?.([{ transform: "rotate(0deg)" }, { transform: "rotate(360deg)" }],
      { duration: 2000, iterations: Infinity }) ?? null;
    return () => spin.current?.cancel();
  }, []);
  useEffect(() => {
    spin.current?.updatePlaybackRate(paused || percent < 3 ? 0 : .35 + percent / 100 * 3);
  }, [paused, percent]);
  return <svg className="cs-fan" viewBox="-60 -60 120 120" role="img" aria-label={t("Temperatura {temp}, ventilador al {percent} %", { temp: label, percent: Math.round(percent) })}>
    <circle className="cs-line" r="56" />
    <circle className="cs-line cs-value" r="56" pathLength="100" transform="rotate(-90)"
      strokeDasharray={`${percent} 100`} opacity={percent < 1 ? 0 : 1} />
    <g ref={strokes} fill="none" stroke="currentColor" strokeWidth="3" strokeLinecap="round" opacity=".55">
      {[0, 120, 240].map(turn => <path key={turn} d="M0-45A45 45 0 0 1 31.8-31.8" transform={`rotate(${turn})`} />)}</g>
    <text className="cs-temp" textAnchor="middle" y="12">{label}</text>
  </svg>;
}
