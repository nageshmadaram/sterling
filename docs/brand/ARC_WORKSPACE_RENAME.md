# SterlingHQ / Arc — compatible workspace rename

## Decision

Arc is the user-facing name for the trading workspace. The other workspace labels remain Echo (radio) and Space (television). Do not use all caps for the Arc wordmark.

## Canonical boundary

- Presentation: use `Arc` for the **workspace**, navigation, home, switching control, module grouping, workspace authorization descriptions, and workspace-local help.
- Broker: retain `Zerodha Kite`, `Kite Connect`, `Kite Login`, Kite user ID, session, credentials, developer portal, account status, orders, GTT, and connector terminology when identifying the actual broker.
- Implementation: do **not** rename `kite` keys, route `/kite`, storage, auth state, API contracts, component modules, strategy names, backend services, symbols, or database records.
- Keep existing themes, desktop docks/bookmarks, mobile navigation/sheets, broker session state, live-trading restrictions and Cloudflare origin unchanged.

## Release

Started from pinned frontend compatible branch release/mobile-releases-navigation-compatible-backend-da354780-20261120 head d6472aae98ad1bc9337c978c3e5354a4dbeac880. Existing published build before this change was 088133fab595cd6b4c2c6bbae1500bc5d3bfff91, but the pinned branch subsequently advanced to d6472aae. Always merge/publish the **latest pinned branch**, never divergent main.

Pre-release checks:
```bash
cd "$HOME/Sterling/frontend"
node --test scripts/tests/arc-workspace-brand.node-test.mjs
npm run build
npx vitest run src/components/__tests__/WorkspaceChooser.test.tsx src/pages/__tests__/WorkspaceRouter.test.tsx src/pages/__tests__/SimpleTerminal.tv.test.tsx src/components/stellar/__tests__/StellarAppShell.test.tsx src/components/stellar/__tests__/StellarHub.test.tsx src/components/kite/__tests__/SpectrumSettings.test.tsx
```

Publication proof must show exactly the same new SHA for `release_commit`, `local_release_commit`, `dev_release_commit`, and `cloudflare_release_commit`, while backend_runtime_sha remains da35478086d324173b2033c01e79681c234f8845. Source comparison alone is not release proof. Revert the pinned release ref to its last known-good commit only through a controlled release rollback if necessary.
