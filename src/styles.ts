/** Styles of the side panel. Everything is scoped under .cs and sized for its 300 px. */
const SPRING = "cubic-bezier(.3,1.3,.45,1)";
const EASE = "cubic-bezier(.2,.8,.2,1)";

export const CSS = `
@property --cs-heat { syntax: "<color>"; inherits: true; initial-value: #4cc2ff; }
.cs { --cs-heat: #4cc2ff; transition: --cs-heat .6s linear; box-sizing: border-box; width: 100%; padding: 0 12px 16px;
  color: #fff; font-size: 14px; line-height: 1.3; }
.cs * { box-sizing: border-box; }
.cs .cs-focus { box-shadow: 0 0 0 2px #fff; }
.cs-dim { color: rgba(235,235,245,.62); } .cs-sm { font-size: 12px; } .cs-b { font-weight: 700; }
.cs-cut { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; min-width: 0; }
.cs-off { opacity: .45; }
.cs-card { position: relative; border-radius: 16px; background: rgba(255,255,255,.07); padding: 12px; margin-top: 8px; }
.cs-view { animation: cs-rise .4s ${EASE}; }
@keyframes cs-rise { from { opacity: 0; transform: translateY(8px); } }

.cs-seg { position: relative; display: flex; padding: 2px; border-radius: 10px; background: rgba(118,118,128,.24); }
.cs-thumb { position: absolute; top: 2px; bottom: 2px; left: 2px; border-radius: 8px; background: rgba(255,255,255,.24);
  transition: transform .42s ${SPRING}; }
.cs-seg-item { position: relative; flex: 1 1 0; min-width: 0; height: 30px; display: flex; align-items: center; justify-content: center;
  font-size: 13px; font-weight: 600; color: rgba(255,255,255,.68); border-radius: 8px; }
.cs-seg-item.cs-on { color: #fff; }
.cs-modes .cs-seg-item { height: 54px; font-size: 10px; }
.cs-mode { display: flex; flex-direction: column; align-items: center; gap: 4px; }
.cs-live { color: var(--cs-mode); }
.cs-mark { position: absolute; top: 6px; right: 8px; width: 7px; height: 7px; border-radius: 50%; background: var(--cs-mode);
  box-shadow: 0 0 8px var(--cs-mode); animation: cs-pop .4s ${SPRING}; }
@keyframes cs-pop { from { transform: scale(0); } }

.cs-top { display: flex; align-items: center; gap: 20px; padding: 2px 4px 6px; }
.cs-fan { width: 104px; height: 104px; flex: none; display: block; }
.cs-line { fill: none; stroke: rgba(255,255,255,.13); stroke-width: 4; stroke-linecap: round; }
.cs-value { stroke: var(--cs-heat); transition: stroke-dasharray 1.2s ${EASE}; }
.cs-temp { fill: #fff; font-size: 34px; font-weight: 800; letter-spacing: -1px; }
.cs-word { font-size: 18px; font-weight: 700; color: var(--cs-heat); }
.cs-chip { display: flex; align-items: center; gap: 8px; font-size: 12px; margin-top: 7px; }
.cs-chip > :first-child { width: 28px; } .cs-chip > :last-child { width: 28px; text-align: right; }
.cs-track { flex: 1; height: 6px; border-radius: 3px; background: rgba(255,255,255,.16); position: relative; overflow: hidden; }
.cs-track i { position: absolute; inset: 0; border-radius: 3px; transform-origin: left; transition: transform 1s ${EASE}; }
.cs-track u { position: absolute; top: 0; bottom: 0; background: rgba(255,255,255,.2); }
.cs-spark { display: block; width: 100%; height: 42px; margin-top: 8px; }

.cs-switch { display: flex; align-items: center; gap: 10px; border-radius: 10px; padding: 4px; margin: -4px; width: calc(100% + 8px); }
.cs-switch + .cs-switch { margin-top: 8px; }
.cs-switch > :first-child { flex: 1; min-width: 0; }
.cs-knob { width: 42px; height: 25px; border-radius: 13px; background: rgba(118,118,128,.4); flex: none; position: relative; transition: background .25s; }
.cs-knob::after { content: ""; position: absolute; width: 21px; height: 21px; top: 2px; left: 2px; border-radius: 50%; background: #fff;
  transition: transform .35s ${SPRING}; }
.cs-on > .cs-knob { background: #34c77b; } .cs-on > .cs-knob::after { transform: translateX(17px); }
.cs-dot { display: inline-block; width: 7px; height: 7px; border-radius: 50%; margin-right: 6px; vertical-align: 1px; }
.cs-note { display: flex; gap: 8px; font-size: 12px; border-radius: 12px; padding: 9px 11px; margin-top: 8px; background: rgba(255,190,80,.14); color: #ffd79a; }
.cs-note.cs-bad { background: rgba(255,84,72,.16); color: #ffb3ab; }

.cs-more { width: 100%; display: flex; justify-content: space-between; align-items: center; padding: 8px 6px; margin-top: 6px;
  font-size: 13px; font-weight: 600; color: rgba(255,255,255,.7); border-radius: 8px; }
.cs-more svg { transition: transform .25s; } .cs-more.cs-open svg { transform: rotate(180deg); }
.cs-buttons { display: flex; gap: 8px; margin-top: 10px; }
.cs-btn { flex: 1 1 0; min-width: 0; text-align: center; padding: 9px 8px; border-radius: 11px; background: rgba(255,255,255,.14); font-weight: 600; font-size: 13px;
  transition: background .25s, color .25s; }
.cs-go { color: #0e141b; font-weight: 700; background: var(--cs-mode); }
.cs-done { display: flex; align-items: center; justify-content: center; gap: 7px; color: var(--cs-mode); background: none;
  font-weight: 700; font-size: 13px; padding: 9px 8px; flex: 1; }
.cs-done svg { animation: cs-pop .4s ${SPRING}; }
.cs-game { font-size: 12px; margin-top: 10px; }
.cs-game-top { display: flex; justify-content: space-between; gap: 8px; font-size: 13px; white-space: nowrap; }
.cs-log { font-size: 10px; white-space: pre-wrap; word-break: break-all; margin-top: 8px; color: rgba(255,255,255,.7); }

.cs-slider { border-radius: 10px; padding: 5px 6px 2px; margin: 6px -6px 0; font-size: 13px; }
.cs-slider > :first-child { display: flex; justify-content: space-between; }
.cs-rail { position: relative; height: 24px; touch-action: none; }
.cs-rail::before, .cs-rail i { content: ""; position: absolute; top: 9px; left: 0; height: 6px; border-radius: 3px; }
.cs-rail::before { right: 0; background: rgba(255,255,255,.2); }
.cs-rail i { background: var(--cs-mode, #fff); }
.cs-rail b { position: absolute; top: 4px; width: 16px; height: 16px; margin-left: -8px; border-radius: 50%; background: #fff; box-shadow: 0 1px 4px #0008;
  transition: transform .2s ${SPRING}; }
.cs-focus .cs-rail b { transform: scale(1.25); }

.cs-chart { display: block; width: 100%; margin: 10px 0 0; overflow: visible; }
.cs-now { transition: transform 1s ${EASE}; }
.cs-halo { fill: var(--cs-heat); transform-box: fill-box; transform-origin: center; animation: cs-halo 2s ease-out infinite; }
@keyframes cs-halo { from { opacity: .6; transform: scale(.5); } to { opacity: 0; transform: scale(1.7); } }

.cs-screen { position: relative; aspect-ratio: 16/9; border-radius: 10px; overflow: hidden; margin-top: 8px;
  background: linear-gradient(160deg,#24415a,#16212e 60%,#243326); display: flex; flex-direction: column; }
.cs-screen-row { flex: 1; display: flex; } .cs-spot { flex: 1; margin: 3px; border-radius: 8px; border: 1px dashed rgba(255,255,255,.14); }
.cs-spot.cs-on { border-color: rgba(255,255,255,.5); }
.cs-hud { position: absolute; background: #000b; border-radius: 3px; padding: 2px 5px; white-space: nowrap; overflow: hidden;
  pointer-events: none; font-weight: 700; transition: opacity .25s; }
.cs-group { display: flex; margin-top: 10px; font-size: 12px; } .cs-group > :first-child { width: 60px; flex: none; padding-top: 5px; }
.cs-pills { display: flex; flex-wrap: wrap; gap: 5px; }
.cs-pill { padding: 5px 9px; border-radius: 13px; background: rgba(118,118,128,.26); color: rgba(255,255,255,.65); font-weight: 600;
  transition: background .2s, color .2s; }
.cs-pill.cs-on { background: #fff; color: #111; }

.cs-hidden *, .cs-hidden *::after { animation-play-state: paused !important; }
@media (prefers-reduced-motion: reduce) { .cs, .cs *, .cs *::after { animation: none !important; transition: none !important; } }
`;
