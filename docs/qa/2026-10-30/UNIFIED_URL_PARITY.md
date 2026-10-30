# Sterling URL Parity — 30 October 2026

## Goal

The previous developer port 5174 ran Vite from the local working tree. A GitHub
merge therefore updated the immutable release on 5180 / Cloudflare but did not
change what 5174 displayed. Refreshing the browser could not repair it.

This change makes the default supervised 5174 URL an independent loopback-only
HTTP/WebSocket alias of the existing 5180 gateway:

```text
  GitHub origin/main
          |
      read-only fetch (reviewed commit)
          |
     immutable build / atomic publish
          |
  gateway 127.0.0.1:5180 <---- Cloudflare HTTPS tunnel
          |
     loopback alias 127.0.0.1:5174
```

The alias forwards all browser requests to the same owned gateway, including
API traffic and WebSocket upgrades. The gateway retains its existing
authentication, request-header sanitation, API enforcement, CSP, and protected
media-document rules. The alias neither modifies the checkout nor routes
broker orders independently.

## Modes

| Mode | 5174 | 5180 / Cloudflare |
| --- | --- | --- |
| Default `./sterling.sh up` after local supervisor upgrade | Published release alias; same committed frontend | Same published release |
| Opt-in `--dev-hmr` or `STERLING_DEV_HOT_RELOAD=1` | Isolated Vite local working tree; may differ deliberately | Same published release |
| Failed publish / insufficient disk / no healthy gateway | Alias refuses to serve old independent frontend | Retains previously verified published build |

The supervisor remains safe against collisions: an unidentified process owning
5174 is **never killed**. It records `DEV_PORT_IN_USE` instead.

## Live checks

The `status` and `urls` commands now report:
- `dev_mode`: `published_alias` or `hot_reload`
- `local_release_commit`, `dev_release_commit`, `cloudflare_release_commit`:
  read from each currently served `/__sterling_web_health`, not stored metadata
- `url_consistency`: `consistent`, `mismatch`, `unverified`,
  `gateway_unavailable`, or `isolated_hot_reload`
- `urls_consistent`: boolean, true only when every required, reachable origin
  actually reports the identical valid release commit

Matching commits do **not** prove the release matches the latest GitHub main.
Use `release_target_commit`, `release_update_pending`,
`release_stale` and `release_failure_reason` for that separate question.
The existing >= 2 GiB disk reserve is retained. Never bypass it to force a
build on a host running trading protection.

## Deployment and activation boundary

**Important:** The existing auto-publisher fetches and compiles committed
frontend files only. It deliberately does not change the supervisor,
Node gateway, active local checkout, process argv, or broker backend. Therefore
merging this server-side patch to GitHub does **not** activate it on the laptop.

The updated `scripts/sterling_stack.py` and
`scripts/serve_release_alias.mjs` must first be present in the laptop's
local checkout through an approved, safe update. The presentation manager
must then be restarted via the existing managed launcher. Its protocol bump to
5 ensures an old supervisor is not mistaken for a current one. Any such
restart must preserve the separate trading backend and all local edits.

Without a remote terminal/desktop agent attached to that laptop, activation
and live localhost/Cloudflare verification are **NOT PERFORMED**. Do not
report live URL consistency from repository-only review.

## Verification

- `node --test scripts/__tests__/serve_release_alias.test.mjs` validates
  read-only health, static routes, backend authentication passthrough, HEAD,
  WebSocket handoff, and upstream loss.
- Focused Python tests validate alias-by-default behavior, developer HMR
  opt-in, supervisor version migration and live per-origin SHA checks.
- `.github/workflows/unified-urls.yml` runs both test suites in CI.

No production deployment or live-trading authorization is implied.
