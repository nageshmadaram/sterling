---
name: asset-check
description: Catches emoji used as icons, sections with no picture, and dead image links.
---

# asset-check

Static and runtime auditing utility for Sterling assets.

- Script runner: `python3 scripts/asset_check.py`.
- Enforces zero raw emojis in actionable UI components, navigation, or buttons.
- Verifies that 100% of declared glyphs in `Icons8Glyph` have implementations in `renderIcons8Path()`.
- Guarantees 100% offline self-containment with zero external network calls.
