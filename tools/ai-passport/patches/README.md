# Historical port patches

These patches are the original port against upstream Launcher 3.1.0. They are
kept for reference only:

- `01-platformio.patch` — platformio env registration (applied; this fork also
  makes `ai-passport` the default env)
- `02-display-longpress-leak.patch` — main-menu grid + `LongPress` fix (applied)
- `03-check-submodules.patch` — Windows-sandbox workaround (not applied; this
  repository uses the upstream git submodules)
- `04-ci-matrix.patch` — CI matrix entry (applied)

`git diff 20f41f0` is the authoritative diff of the integrated port.
