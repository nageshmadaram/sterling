# SterlingHQ brand migration

Date: 2026-11-20. Status: draft source change, not a deployment certificate.

**Decision:** Customer-facing product brand: **SterlingHQ**. KITE, Echo Radio and Space TV retain their names. Public domain remains `www.sterlinghq.me`. This is not a legal registered-entity name change.

**Scope:** Web titles/metadata, static and React sign-in/MFA, app navigation, account/Help/About, accessible text, PWA and mobile display name, selected Telegram/push wording, tests.

**Compatibility:** Do not rename `nageshmadaram/sterling`, `STERLING_*` variables, `sterling.sh`, service units, `/api/*`, cookies, local/session storage, event identifiers, database keys, role names, PWA `id`/`start_url`/`scope`, icon paths, `com.sterling.mobile`, or `sterling://` deep links. Keep SHADOW/SAFE_MODE, broker access, orders, exit/recovery and risk gates unchanged.

## Release acceptance and rollback
1. Review for brand-only changes with unchanged security and trading controls.
2. After a clean dependency install, run `cd frontend && node --test scripts/tests/brand-consistency.node-test.mjs scripts/tests/login-presentation.node-test.mjs && npm run build`.
3. Run React/Vitest and Playwright sign-in/MFA, 320/390px mobile and desktop, navigation, Help/About, account and PWA tests.
4. Validate Telegram admin/user bot menus and push notification titles on a test account; do not rotate tokens or change BotFather usernames.
5. Verify existing installed PWA upgrades without duplicate installation or lost session/preferences, and verify native mobile deep links.
6. Obtain exact SHA compatibility/review evidence before merging and publishing. Verify `/__sterling_web_health` and `/sterling-build.json` locally and on `https://www.sterlinghq.me`.
7. If incompatible, restore the prior reviewed frontend SHA and copy. Never roll back live order state as part of branding.

## Separately approved future work
- Optional GitHub repository slug rename only after auditing OAuth/GitHub Apps, Actions, remotes, webhooks and release scripts.
- Legal registered entity, GST, invoices, email sender, BotFather bot identity, app-store listing and third-party branding.
- Logo/icon/splash artwork and historical docs/identifier cleanup.

**Evidence limits:** GitHub-source modifications do not establish npm build, E2E, device acceptance, independent review or production deployment.
