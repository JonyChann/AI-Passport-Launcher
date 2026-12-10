# AI Passport porting tools (historical)

These scripts were used to dump, split and analyse the stock AI Passport
firmware while the port was developed. They are kept for provenance; several
commands still use the original Windows workspace paths (`dump\`, `out\`,
`COM8`). Adjust the paths (and the serial port) before running.

- `firmware/` — dump/split/scan/analyse an ESP flash image
- `test/` — serial monitor, key telemetry and input-patch helpers
- `patches/` — the historical port patches. `01`, `02` and `04` are already
  applied in the tree; `03` was a Windows-sandbox-only workaround and is
  intentionally not applied.

The flash/restore wrappers live in the repository `scripts/` directory.
