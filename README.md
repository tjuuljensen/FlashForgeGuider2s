# FlashForge Guider 2s for Home Assistant

A Home Assistant integration for the FlashForge Guider 2s printer.

## Features

- Printer state sensor (online/printing/offline) with attributes for temperatures and job details.
- Progress sensor (percentage).
- Online binary sensor.
- MJPEG camera entity for the built-in stream.
- Buttons to pause, resume, stop or emergency stop a print.
- Services for the four button actions, manual refresh and nozzle and bed temperature settings.

## Installation

1. Install via [HACS](https://hacs.xyz/) as a custom repository (`https://github.com/tjuuljensen/FlashForgeGuider2s`), or copy the `custom_components/flashforge_guider2s` folder to `/config/custom_components/flashforge_guider2s`.
2. Restart Home Assistant.
3. Go to Settings → Integrations → Add integration → search for “FlashForge Guider 2s”.
4. Power on the printer for initial configuration. Enter the printer IP (and port if different from default 8899). Assign a static IP in your network for reliability.

## Startup and polling

Existing entries load even when the printer is powered off. While the first
status request runs in the background, the state sensor shows `offline`,
the online sensor is off and progress is unavailable. The first request
has a two-second timeout. Subsequent requests allow five seconds each.

The integration checks again every 60 seconds by default. Change the interval
in the integration options or call `flashforge_guider2s.refresh` after power-on.
Pass `ip_address` to target one printer. Omitting it targets **all loaded
printers**, including for control and temperature actions.

## Debug timings

To measure startup, merge these settings into `configuration.yaml` before
restarting Home Assistant. Remove the override after troubleshooting.

```yaml
logger:
  logs:
    custom_components.flashforge_guider2s: debug
```

Look for `Setup complete` to see total entry setup time and the time spent
loading platforms. `Initial refresh completed` reports printer response time
separately. Later refreshes include their duration and online or offline result.

## Compatibility

Developed and tested with FlashForge Guider 2s. Other models may work but are unverified. Please open an issue if you test another model successfully (or encounter problems).

## Credits

Based on the original [FlashForge Adventurer 3 integration](https://github.com/modrzew/hass-flashforge-adventurer-3) by modrzew.
