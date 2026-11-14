# Sterling Control token specification

Source: `frontend/src/sdl/tokens.ts`. Generated values; update the authority and run `npm run sdl:tokens`.

| SDL role (`--sdl-…`) | Light | Dark |
|---|---|---|
| bg-canvas | #F5F6F8 | #111318 |
| bg-surface | #FFFFFF | #191D24 |
| bg-subtle | #EDF0F4 | #242A34 |
| bg-raised | #FFFFFF | #202631 |
| text-primary | #18202B | #F2F4F8 |
| text-secondary | #4B5563 | #C0C8D4 |
| text-tertiary | #5C6878 | #A1ADBE |
| border-default | #D5DAE2 | #3B4554 |
| border-strong | #7B8796 | #7B8796 |
| action | #6D28D9 | #C4B5FD |
| action-hover | #5B21B6 | #DDD6FE |
| action-foreground | #FFFFFF | #211331 |
| selection | #F2EEFF | #302445 |
| focus | #0E7490 | #67E8F9 |
| state-disabled | #5C6878 | #A1ADBE |
| state-readonly | #EDF0F4 | #242A34 |
| state-invalid | #B42318 | #F97066 |
| state-pending | #2457C5 | #9DBBFF |
| status-success | #1F7A4D | #62D8A4 |
| status-warning | #855000 | #F2B65A |
| status-danger | #B42318 | #F97066 |
| status-information | #2457C5 | #9DBBFF |
| state-unknown | #5C6878 | #A1ADBE |
| state-stale | #855000 | #F2B65A |
| state-partial | #855000 | #F2B65A |
| state-blocked | #B42318 | #F97066 |
| state-halted | #B42318 | #F97066 |
| state-reconciling | #2457C5 | #9DBBFF |
| execution-pending | #2457C5 | #9DBBFF |
| execution-confirmed | #1F7A4D | #62D8A4 |
| protection-confirmed | #1F7A4D | #62D8A4 |
| protection-unverified | #855000 | #F2B65A |
| connection-connected | #1F7A4D | #62D8A4 |
| connection-disconnected | #B42318 | #F97066 |
| chart-grid | #D5DAE2 | #3B4554 |
| chart-label | #4B5563 | #C0C8D4 |
| chart-crosshair | #5C6878 | #A1ADBE |

Utility actions do not overwrite workspace accents, BUY/SELL, market direction, profit/loss, execution state or study palettes. `market-up`/`market-down` and existing `--k-*` financial roles retain their own authority. Execution/protection/connectivity status tokens are display roles, not evidence that a state is established.

Main text uses 14px/20px, labels 13px/18px, supporting text 12px/16px, headings 24px/32px and sections 18px/26px. The default sidebar is 248px (64px collapsed), header 56px, page gutters 24px (16px on phones), controls 36px (44px touch), table rows 40px (36px compact). Legacy SDL scale remains compatible; Control overrides only its scoped defaults.

```json
{
  "spacing": {
    "1": 2,
    "2": 4,
    "3": 8,
    "4": 12,
    "5": 16,
    "6": 20,
    "7": 24,
    "8": 32,
    "9": 40,
    "10": 48
  },
  "layers": {
    "base": 0,
    "sticky": 10,
    "dock": 20,
    "popover": 100110,
    "overlay": 210000,
    "toast": 220000,
    "banner": 230000
  },
  "controls": {
    "compact": 28,
    "regular": 32,
    "comfortable": 40,
    "touch": 44
  },
  "fonts": {
    "sans": "system-ui, -apple-system, 'Segoe UI', Roboto, 'Helvetica Neue', Arial, sans-serif",
    "mono": "ui-monospace, SFMono-Regular, Menlo, Consolas, 'Liberation Mono', monospace"
  },
  "radii": {
    "sm": 4,
    "md": 8,
    "lg": 14,
    "full": 9999
  },
  "icons": {
    "inline": 12,
    "control": 16,
    "nav": 20
  },
  "motion": {
    "fast": "120ms",
    "base": "200ms",
    "slow": "320ms",
    "standard": "cubic-bezier(0.2, 0, 0, 1)",
    "exit": "cubic-bezier(0.4, 0, 1, 1)"
  }
}
```

Legacy mapping is explicit in `controlTheme.ts`: neutral `--k-*`, `--bg-*`, `--text-*`, `--border-*`, `--st-ui-*` resolve to SDL. `--accent` is never aliased. Disabled controls retain readable text plus native disabled state; read-only, invalid and pending use separate states. Essential controls use border-strong; decorative panels use border-default. Focus uses its own contrast-tested token.

The machine-readable `tokens.json` also exports the complete shared type and elevation scales. Control composition sets its scoped 14px/20px body, 24px/32px title and minimum supporting type; it does not redefine financial or chart-study colors. See `components.md` for composition and interaction contracts.
