# AGENTS.md

Guide for agents working on CoreSense.

## Environment

- Source of truth: `~/Proyectos/CoreSense` inside WSL (Ubuntu-24.04). A copy under OneDrive on Windows is the old pre-git version; do not edit it.
- Node and pnpm come from nvm: run commands through `bash -ic`.
- The plugin only runs for real on a Steam Deck. Everything else is tested with simulated hardware.

## Repository rules

- Branches: `main` (released), `testing` (validated on the Deck before release), feature branches. Open pull requests into `testing` first.
- Do not merge into `main`, publish releases or force push without the owner's authorization.
- No AI attribution: no `Co-Authored-By` trailers for agents and no "Generated with" lines in commits or pull requests. The owner is the only contributor.
- Never claim something was validated on a Steam Deck if it was only tested in WSL.
- No telemetry, external services or credentials.
- The user must never need Desktop Mode or a terminal: every action and diagnosis belongs in the panel.

## Structure

- `main.py`: Decky backend. Loop every second: availability checks, heartbeat of the fan session, automatic re-engage while the user wants control, overlay sync.
- `py_modules/coresense/`
  - `hardware.py`: sensors (hwmon), fan interface checks per board (`BIOS`: LCD and OLED), TDP (`amdgpu/power1_cap`).
  - `control.py`: fan modes, thermal settings, the user's values for each mode (`book`) and the adaptive RPM floor.
  - `platform_control.py`: systemd helpers, availability reasons (`PERMANENT` ones disable the toggle), journal, emergency restore.
  - `session.py`: handover to the systemd agent (lease, timer, guard).
  - `prefs.py`: panel preferences (`auto_start`, `record`, overlay), stored in `preferences.json`.
  - `games.py`: running game detection (`/proc`), per-game settings (`profiles.json`) and the speed learned for each game (`learned.json`).
  - `record.py`: local record of each game (`partidas.csv` in the plugin log folder, one line per second, at most two 3 MB files), its summary and the export to Downloads.
  - `overlay.py`: finds mangoapp's `MANGOHUD_CONFIGFILE`, writes the CoreSense config in place and restores Steam's.
- `systemd/`: agent and units copied to `/run` (`coresense-fan.service`, `coresense-restore.service`, `coresense-restore.timer`).
- `src/`: panel. `index.tsx` (polling, tabs, toasts), `status.tsx`, `curve.tsx`, `overlay.tsx`, `ui.tsx` (controls, fan), `styles.ts`, `i18n.ts` (Spanish and English texts; Spanish is the key, also for backend messages), `api.ts` (types, backend calls and the shapes drawn on the chart, which mirror `control.py`).
- `tools/package.py`: builds `out/CoreSense-v<version>.zip`.

## Backend API

`get_state`, `save_settings(values, use)`, `set_profile(bool)`, `delete_profile(appid)`, `save_preferences`, `set_enabled(bool)`, `recover`, `get_log`, `get_games`, `export_games`.

## Backend events

`curve_changed(app, previous, has_profile, low, high, mode)`: emitted when the running game changes while fan control is on.

## Languages

Spanish and English, chosen from Steam's language. Write texts in Spanish through `t()`; messages from the backend are shown with `said()`. Every new text needs its English version in `src/i18n.ts`: the typecheck covers the panel and `tests/test_translations.py` the backend.

## Validation

```sh
python3 -B -m unittest discover -s tests
pnpm run typecheck && pnpm run build
python3 tools/package.py
```

## Releases

Bump `version` in `package.json`, build, package, and attach the ZIP to a GitHub release after the owner approves.
