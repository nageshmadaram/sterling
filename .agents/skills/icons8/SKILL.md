---
name: icons8
description: Picks icons from one unified pack and keeps the entire project consistent without style drift.
---

# icons8

Maintains icon uniformity across all workspaces (Kite trading, Echo radio, Space TV, Admin, Navigation, Sheets).

- Enforces a single cohesive vector line weight (1.8px standard, 2px micro) and geometry.
- Central component: `frontend/src/components/icons8/Icons8Icon.tsx` (`Icons8Icon` and `renderIcons8Path`).
- Self-contained offline: Zero runtime dependency on live CDNs or icons8.com.
- Master toggle awareness: Responds to `useIcons8Experience` and `data-icons8` attribute.
