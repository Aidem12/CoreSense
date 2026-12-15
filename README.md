# CoreSense

Decky Loader plugin for Steam Deck that keeps CPU and GPU temperatures inside a range you choose, and replaces Steam's performance overlay with a horizontal overlay you can configure metric by metric. Everything is done from the Quick Access Menu: no Desktop Mode or terminal needed.

The panel is in Spanish.

## Features

### Adaptive fan control (Steam Deck LCD)

- **Fan curve**: set a minimum and a maximum temperature and the fan speed (%) you want at each of them. The curve has three parts: between the two temperatures the speed follows a straight line; above the maximum and below the minimum the line turns steeper, by an angle you choose (45–85°, 60° by default, as drawn on the panel chart). Above the maximum it climbs faster to 100 %; below the minimum it slows down faster to the fan's floor (about 30 %), and from there SteamOS decides on its own, so the fan can stop at idle. Changes are still rate limited, so the fan never jumps at once. The panel draws the curve and the current point.
- Changes are smoothed and rate limited (faster up than down) so the fan does not pulse.
- **Spike filter**: a rise has to last a few seconds (8 by default, adjustable 0–20) before the curve reacts, so opening an app or loading a game does not spin the fan up. Readings from the maximum + 5 °C always count at once.
- The curve follows the hottest of CPU and GPU.
- **Per-game profiles**: while a game is running, give it its own curve. It is used only while that game is open; otherwise the global curve applies. Saved profiles can be deleted from the panel.
- **Notifications**: when a game starts, a toast shows its name and the curve in use (custom or global, with its range); when it closes, it shows that the global curve is back. Only while fan control is on.
- **The toggle remembers your choice.** If SteamOS takes the fan back (for example when it applies its own settings) or a check fails, CoreSense returns control to SteamOS safely, explains what happened in the panel and re-engages automatically when it can.
- **Start with the console** (optional): turns fan control on every time Decky starts.
- Valve's controller keeps the factory curve and can always ask for more cooling, including for the SSD.

### On-screen overlay (Gaming Mode)

A horizontal bar like Steam's level 2 overlay, drawn by Steam's own `mangoapp`. Each metric can be turned on or off:

FPS, 1 % and 0.1 % low FPS, frametime graph, CPU/GPU usage, temperature, power and clock, RAM, VRAM, battery %, remaining battery time, battery power, TDP limit, fan RPM and throttling warning. You can also pick the position and font size.

While it is on, it takes the place of Steam's Performance Overlay level. Turning it off gives back the level Steam had.

### Diagnostics in the panel

- **Fan log**: the latest entries of the fan services for this boot.
- **Return control to SteamOS**: emergency button that stops CoreSense and restarts SteamOS's fan control.

## Install

1. If you had the old **Decky Thermal Guardian** installed, uninstall it from Decky first.
2. Download `CoreSense-v*.zip` from the [latest release](https://github.com/Aidem12/CoreSense/releases/latest).
3. In Gaming Mode: **… → Decky → Settings → Developer → Install Plugin from ZIP File**.

The plugin asks Decky for root access to manage temporary systemd units and the fan.

## Supported hardware

| | Monitoring | Overlay | Fan control |
|---|---|---|---|
| Steam Deck LCD (Jupiter, BIOS F7A0106 or later, recognised Valve fan controller) | Yes | Yes | Yes |
| Steam Deck OLED | Yes | Yes | No |

If the fan controller files of SteamOS do not match a supported Valve revision, fan control stays off and the panel says why.

## Safety

- Monitoring and the overlay only read sensors.
- When fan control starts, CoreSense checks Valve's controller and its recovery units, arms an independent systemd timer and only then takes over. The timer checks every 15 seconds and gives the fan back to SteamOS even if Decky stops.
- Decky renews a 7 second permission. If it lapses, the console sleeps, a sensor disappears or the fan does not spin, the adaptive service stops and SteamOS gets control back. A systemd watchdog also checks the service every 12 seconds.
- Temporary units live in `/run` and disappear on reboot. Only the fan curves (global and per game) and panel preferences are saved.

If the panel stops responding, restart the console: SteamOS always starts with its own fan control.

## Development

Requirements: Node.js 22, pnpm 9 and Python 3.

```sh
pnpm install --frozen-lockfile
pnpm run typecheck
pnpm run build
python3 tools/package.py              # out/CoreSense-v<version>.zip
python3 -m unittest discover -s tests  # backend tests with simulated hardware
```

On Windows, `build-and-package.ps1` runs the same steps.

## License

BSD 3-Clause. See [LICENSE](LICENSE).
