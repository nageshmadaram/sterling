---
name: ux-check
description: Finds and implements the states nobody drew - empty, loading, error, and keyboard traps.
---

# ux-check

Ensures complete visual, ergonomic, and keyboard-accessible state coverage across every screen and component.

- Coordinated via `frontend/src/components/icons8/Icons8StateView.tsx`.
- Ensures every list, feed, and dock has explicit handlers for:
  - `.Empty`: Meaningful illustration and CTA
  - `.Loading`: Non-blocking, non-repeating animated loader
  - `.Error`: Clear diagnostics and recovery actions
- Enforces keyboard path traversal: `Enter` executes primary action, `Escape` dismisses or backs out, with full `aria-live` announcements.
