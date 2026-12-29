# Changelog

## 1.3.2 (2026-12-29)

- Restored the deployed 1.3.1 feature set in the source repository. Existing
  config entries, eight entity identities and seven services are preserved.
- Start with an offline reading and check the printer once in the background.
  State, progress and connectivity now share the same polling cycle.
- Bound the initial status check to two seconds and subsequent status and
  control requests to five seconds. Close sockets on errors and cancellation.
- Log setup, platform loading and printer refresh durations at debug level.
- Await printer service handlers, unload buttons with the other platforms
  and reload cleanly when the polling interval changes.
