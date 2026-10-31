# KITE orange brand regression — 2026-10-30

## Cause

The theme-consistency audit modified the light-mode `--k-brand` token
from the original `#f06428` to `#b94714`, and the `--k-orange`
token from `#ff5722` to `#b83a13`. Existing UI declarations such as
`border-bottom: 2px solid var(--k-brand)` did not change. Their
computed colors changed because the underlying values did.

The later KITE Europe appearance also mapped `--k-brand` to the
navy `--accent-primary`, overriding the established Kite identity.

## Repair

| Role | Light | Dark | Usage |
| --- | --- | --- | --- |
| `--k-brand` | `#f06428` | `#ff7a45` | Original brand decoration, borders, progress |
| `--k-orange` | `#ff5722` | `#ff7a45` | Original orange decorative accent |
| `--k-brand-fill` | `#b94714` | `#ff7a45` | Button and badge fills with `--k-on-accent` text |
| `--k-orange-fill` | `#b83a13` | `#ff7a45` | Orange solid controls with inverse text |

Dedicated `--k-kite-orange` and `--k-kite-orange-fill` identity tokens
keep the brand orange inside Europe. Europe continues to use navy for
its independent generic semantic accent, so only brand-identity elements
remain orange.

Standard light-mode `#f06428` gives about 3.20:1 with white and is
not appropriate under normal-size white text. The accessible solid
`#b94714` gives about 5.28:1 with white. The implementation uses the
separate fill token for white-on-orange controls and for small foreground
labels. It does **not** darken the user's brand-colored borders.

## Boundaries

No broker execution logic, order semantics, strategy settings, backend
runtime, media playback or user preferences were changed. Explicit
user-selected custom accents are not removed.

Source-based token and alias checks were performed. Unit tests were
updated; GitHub CI and device screenshots require actual runners.
The already-running local host can remain stale until its frontend
release publisher successfully fetches/builds the new main commit.
