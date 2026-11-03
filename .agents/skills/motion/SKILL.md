---
name: motion
description: Decides what deserves to move, picking duration and Material 3 curves, with full reduced-motion support.
---

# motion

Coordinated motion design for interactive transitions and micro-interactions.

- Standard stylesheet: `frontend/src/styles/motion.css`.
- Google Material 3 curves:
  - `--motion-ease-standard`: `cubic-bezier(0.2, 0, 0, 1)`
  - `--motion-ease-decelerate`: `cubic-bezier(0.05, 0.7, 0.1, 1)`
  - `--motion-ease-accelerate`: `cubic-bezier(0.3, 0, 0.8, 0.15)`
- Duration scale: Instant (80ms), Fast (150ms), Standard (240ms), Deliberate (400ms).
- Strict `@media (prefers-reduced-motion: reduce)` override disabling non-essential transitions.
