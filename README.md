# CoreSense

Decky Loader plugin for Steam Deck that keeps CPU and GPU temperatures inside a range you choose with as little fan noise as possible, and replaces Steam's performance overlay with a horizontal overlay you can configure metric by metric. Everything is done from the Quick Access Menu: no Desktop Mode or terminal needed.

The panel is in English or Spanish. It follows the language of the console: Spanish if Steam is in Spanish, English for any other language.

## Features

### Adaptive fan control

- **Five modes**: Quiet, Normal, Loud, Strong (Loud with a lower top speed) and Custom (your own curve). In Spanish: Silencioso, Normal, Ruidoso, Fuerte and Propia. Browsing a mode only shows it; its button activates it and replaces the previous one.
- **Customize every mode**: the temperature where cooling starts (45–70 °C), the limit (50–75 °C), the top speed (3000–7000 RPM) and how fast it speeds up. Each mode keeps its own values. **Save** stores them without changing the mode in use and **Defaults** brings back the plugin's.
- **It adapts to each game.** Instead of following a fixed curve, every mode but Custom holds a temperature inside your range by learning the fan speed that game needs. The learned speed is remembered per game and used as the starting point next time.
- **Contained before it is hot.** Up to the limit each mode has a top speed (by default Quiet 4500, Normal 5300, Strong 5800 and Loud 6300 RPM). From the limit it opens gradually and reaches full speed at 80 °C, in every mode. Two readings in a row at 90 °C ask for full speed at once. Full speed at 80 °C does not guarantee that the console never goes above it: past that point only a lower FPS or TDP limit helps.
- **No surges.** It follows the median of the last 15 seconds of the hottest of CPU and GPU, so opening an app or loading a level is not heard, and the speed changes slowly.
- **Custom**: choose the fan speed at the start and at the limit, how long a spike is ignored and how steeply the fan slows down below the start. From the limit it also goes in a straight line to full speed at 80 °C. Curves saved by earlier versions become this mode; limits above 75 °C come down to 75 °C.
- **Below the start SteamOS decides**, so the fan can stop at idle. CoreSense can only ask for more speed than SteamOS, never less: SteamOS's own curve (dashed on the chart) is the quietest possible.
- **Per-game settings**: while a game is running, give it its own mode and values. They are used only while that game is open.
- **Notifications**: when a game starts or closes, a toast shows the mode and range in use. Only while fan control is on.
- **The toggle remembers your choice.** If SteamOS takes the fan back (for example when it applies its own settings) or a check fails, CoreSense returns control to SteamOS safely, explains what happened in the panel and re-engages automatically when it can.
- **Start with the console** (optional): turns fan control on every time Decky starts.
- Valve's controller keeps the factory curve and can always ask for more cooling, including for the SSD.

### On-screen overlay (Gaming Mode)

A horizontal bar like Steam's level 2 overlay, drawn by Steam's own `mangoapp`. Each metric can be turned on or off:

FPS, 1 % and 0.1 % low FPS, frametime graph, CPU/GPU usage, temperature, power and clock, RAM, VRAM, battery %, remaining battery time, battery power, TDP limit, fan RPM and throttling warning. You can also pick the position and font size.

While it is on, it takes the place of Steam's Performance Overlay level. Turning it off gives back the level Steam had.

### Diagnostics in the panel

- **Fan log**: the latest entries of the fan services for this boot.
- **Games**: a short summary of the last three (temperature, speed, surges). Save the full record to Downloads as a CSV file. It covers the latest hours of play, stays on the console and is never sent anywhere. Turn it off with **Save game stats** in More options; what was already saved is kept.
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
| Steam Deck OLED (Galileo, BIOS F7G0007 or later, recognised Valve fan controller) | Yes | Yes | Experimental |

Fan control on OLED uses the same checks and recovery as on LCD, with Valve's own OLED profile underneath, but it has only been tested with simulated hardware. The defaults were tuned on an LCD: adjust each mode to your liking.

If the fan controller files of SteamOS do not match a supported Valve revision, fan control stays off and the panel says why.

## Safety

- Monitoring and the overlay only read sensors.
- When fan control starts, CoreSense checks Valve's controller and its recovery units, arms an independent systemd timer and only then takes over. The timer checks every 15 seconds and gives the fan back to SteamOS even if Decky stops.
- Decky renews a 7 second permission. If it lapses, the console sleeps, a sensor disappears or the fan does not spin, the adaptive service stops and SteamOS gets control back. A systemd watchdog also checks the service every 12 seconds.
- Temporary units live in `/run` and disappear on reboot. Only the fan settings (global and per game), the speed learned for each game, the panel preferences and the record of recent games are saved.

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
