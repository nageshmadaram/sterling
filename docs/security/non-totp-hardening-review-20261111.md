# Sterling non-TOTP security hardening — isolated candidate

Status: **DRAFT / RELEASE NO-GO**. No merge, deployment, Cloudflare rule change, broker request, or service restart is authorized by this change.

## Separation from mandatory user TOTP

PR #606 owns Sterling's user MFA, admin lifecycle, sessions and token revocation. This branch does **not** modify those implementations, and must not be merged without reconciling the current main and testing against the MFA rollout.

## Finding: standalone Syndicate execution server

Source audit found a separate FastAPI server in `syndicate-options-engine/main.py` with:

- Unrestricted `allow_origins=["*"]` CORS.
- Broker configuration and automatic login endpoints handling user IDs, passwords, TOTP material, API secrets and tokens.
- Live order, positions, position exit and `/kill-switch` endpoints without a first-party authorization dependency.
- Raw broker access tokens returned in `/api/kite/configure` responses and saved in `.env.runtime` (file mode 0600); encryption at rest is not provided in this legacy flow.
- `/health` includes Kite user details and available margin.

**Public reachability of this server is unknown.** Do not claim the named production Cloudflare tunnel routes to this process until routing is verified separately. The legacy server is not the canonical Sterling execution pipeline.

## Implemented on this branch

- Pure-ASGI `LegacyOperatorGuard` protects every operational HTTP path, including `/health`, `/kill-switch`, all `/api/*`, and API documentation. Only the static root page is exempt. WebSockets are refused.
- Unset, short (<32 printable ASCII characters), excessive (>256), whitespace-containing, or otherwise invalid `SYNDICATE_OPERATOR_TOKEN` fails closed with 503; incorrect or duplicate Authorization headers return 401. Constant-time comparison is used. Token length alone does not establish cryptographic randomness; generate it securely and keep it outside the repository.
- `SYNDICATE_CORS_ORIGINS` is an explicit-origin list, empty by default, requiring HTTPS except local loopback. No wildcard origins, methods or request headers.
- Removes legacy access-token return from the configuration API, removes API secret and access-token localStorage persistence in the legacy HTML UI, and clears previously cached browser credentials on page initialization.
- The standalone browser now pins all broker credential requests to its own HTTPS origin (HTTP only for localhost/loopback); editable/saved alternate API URLs and API-key localStorage persistence are disabled.
- HTML injection defense: every untrusted search/signal/position field is escaped before innerHTML rendering, and generated copy/order/square-off controls use delegated indexed actions instead of embedding untrusted strings inside JavaScript. Browser tests exercise executable-looking payloads without broker IO.
- Static HTML inline event handlers have been eliminated; the root response receives a script/style SHA-256 hash-based Content Security Policy without unsafe-inline or unsafe-eval. connect-src is restricted to same-origin, with anti-framing and disallowed external resources. Static CSS/JS hash drift or reintroduction of inline events fails closed.
- Redacts Kite redirect URLs and additional exception text in legacy broker OAuth, startup, market-data worker, configuration and auto-token logs; some third-party failure paths still require end-to-end evidence. Adds `Cache-Control: no-store`, no-sniff, frame-denial and no-referrer headers to legacy responses.
- Removes broker user ID, user name, token mode and balance details from the guarded `/health` response; source-only regression test prevents their reintroduction.
- Replaces runtime plaintext `.env.runtime` persistence with authenticated Fernet-encrypted `.env.runtime.enc`, under a distinct environment-only `SYNDICATE_CREDENTIAL_KEY`. The vault has explicit schema and broker-field allowlisting, private 0600 regular-file verification, atomic writes, fsync and ciphertext read-back. The old plaintext file is never auto-deleted and **blocks startup and persistence until an explicitly reviewed migration/recovery procedure retires it**. Legacy plaintext remains at rest until that separate action is performed.
- **Defense in depth against independent broker order placement:** the standalone runtime refuses startup or background worker admission unless `PAPER_MODE=true`, and `KiteOrderRouter` refuses construction with `paper_mode=False`. Mutating Kite order/modification/cancellation and exchange-stop code has now been physically removed from the standalone router; paper-only methods still guard against runtime mutation. The canonical Sterling execution pipeline is unchanged.
- Security-focused isolated unit tests in `syndicate-options-engine/tests/test_operator_guard.py`; they require no broker/network connection.

## Executed isolated security verification (not production release approval)

- At updated candidate PR head `55d4ba35b8eca8ec6b6ebc4d282bd20cdd51c547`: 67/67 Python legacy tests PASS, 5/5 Node-renderer/event tests PASS, Python compilation PASS. Tests cover authenticated local operator recovery, exit confirmation refusal, removal of mutating Kite order APIs, search/signal/position XSS strings, safe event dispatch and fixed HTTPS API origin.
- In a disposable local Chrome/Playwright harness serving the exact static HTML with the computed CSP header: HTTP 200, 0 inline DOM event attributes, 17 static action controls, script executed, tab navigation succeeded, 0 uncaught JS exceptions, and 0 CSP violations. This is **not** a real authenticated broker integration test.
- No broker orders, credential migration, public deployment or production service restart occurred.

## Local-only recovery interface for the retired engine

The legacy HTML client deliberately remains unauthorized for protected API operations. A new `syndicate-options-engine/legacy_operator_cli.py` offers an explicit operator-only local interface for **tracked paper positions**, using a private credential entered with `getpass` (never an argument, URL, browser localStorage or saved configuration).

The CLI has a fixed `127.0.0.1:9000` destination, uses no proxy or redirects, and supports:

```bash
# Run only after independent approval of the legacy paper engine on the local host:
python3 syndicate-options-engine/legacy_operator_cli.py status
python3 syndicate-options-engine/legacy_operator_cli.py positions

# Explicit interactive actions; NO action is submitted without fresh
# paper-mode/position evidence and an exact confirmation phrase:
# python3 syndicate-options-engine/legacy_operator_cli.py exit --trade-id '<verified paper trade ID>'
# python3 syndicate-options-engine/legacy_operator_cli.py exit-all
```

The `exit-all` command invokes the legacy `/kill-switch`, whose actual behavior is to square off only **tracked legacy positions**; it is not a global broker kill switch. Real broker holdings, untracked exposure, protective orders and the canonical Sterling emergency controls are **not** handled by this tool. An existing historical live position must be reconciled directly against the broker and the canonical recovery procedure before any service transition. The CLI has offline mocked-negative tests; no actual exit call or live broker test was performed.

The independent standalone `KiteOrderRouter` now contains **no mutating Kite order APIs** (`place_order`, `modify_order`, `cancel_order`, etc.). Its price/size calculations are paper-only. This is a stronger invariant than a runtime flag alone. It deliberately prohibits using the legacy engine as a real-money emergency-exit mechanism; the canonical broker path owns that capability.

## REQUIRED before any deployment

1. Confirm whether the legacy server is launched or reachable via Cloudflare, gateway routing, Docker, or an externally bound port. If unused, disable exposure and avoid starting a second trading engine.
2. Confirm the canonical trading safety gates remain OFF and SAFE_MODE engaged. Do not enable live trading or clear safety faults.
3. Encrypted vault implementation and offline migration tests are added, **not executed or independently approved**. Stage a migration only in a controlled maintenance window, verify encrypted recovery with independently held keys, and obtain explicit authorization before retiring the original plaintext file. Do not delete existing credentials or historical evidence automatically. Existing `.env.runtime` prevents service startup by design.
4. Verify all remaining OAuth/third-party exception paths and prove tokens never reach API responses, browser storage, logs or frontend state. Update dependent UI and acceptance tests.
5. Integrate an authorized first-party session or a reviewed token flow into the legacy UI. As written, authenticated API calls from the old HTML cannot work until they supply the bearer token. Never embed the bearer token in frontend JavaScript, public environment files, URLs or local storage.
6. Verify emergency square-off capability through an independently authenticated route. The new guard intentionally restricts `/kill-switch`, and the paper-only gate deliberately disables this standalone server for existing live portfolios; **do not deploy without a proven and independently authorized emergency exit and broker exposure reconciliation**.
7. Replace or adapt health checks because operational `/health` now requires authorization, and the response no longer provides account identity, token mode or balances. Validate monitoring consumers against the minimal schema.
8. Run isolated unit tests, full backend regressions, browser/mobile acceptance, dependency scanning, credential-leak scanning and an independent security/risk review. Static source inspection alone does not certify correctness.
9. Verify network isolation: backend and legacy engine bind only to loopback/private interfaces, no exposed Uvicorn debug ports, and Cloudflare routes only the intended gateway.
10. Record release SHA, test evidence and rollback plan; keep the PR in draft until checks and compatibility gates pass.

## Encrypted vault rollout (documentation only — do not run on production yet)

The encryption key must be generated by the operator using a cryptographically secure generator and provisioned through a private, service-owned environment or secrets manager; **never** put it in Git, public HTML, browser storage, a command argument, screenshots, or `.env.runtime`. It must be backed up under independent access control before migration. Losing the key makes stored credentials unrecoverable without broker reauthentication.

`SYNDICATE_CREDENTIAL_KEY` must be a valid Fernet key, independently generated from the app JWT, Kite API secret and the operator API token. The `cryptography` package is required in the standalone legacy runtime.

On a disposable **non-production copy** only, an operator may stage migration with:

```bash
# The key must already exist in the process environment (do not echo it).
python3 syndicate-options-engine/credential_vault.py stage-migration \
  --legacy-path /path/to/isolated-copy/.env.runtime
```

Expected: an encrypted `.env.runtime.enc` private file is created and decrypted/compared without printing secrets; the original remains unchanged. This staging operation **does not** complete migration or make the runtime deployable. The runtime refuses to load or write while the original plaintext file exists. The approved maintenance procedure must include plaintext source handling and all copies/backups, key recovery, rollback, and credential rotation as needed.

A fresh runtime without an existing vault can start in paper-only mode but cannot persist a Kite session unless the encryption key is configured. Credentials are never placed in frontend localStorage.

**Not yet provided:** a verified production-compatible first-party login adapter for this legacy UI, a tested emergency exit, independent security review, recovery drill and executed CI.

## Verification commands (non-trading)

From the repo root:

```bash
python3 -m unittest discover -s syndicate-options-engine/tests -p 'test_*.py' -v
node --test syndicate-options-engine/tests/test_legacy_browser_xss.cjs
# Includes tests of encrypted vault, tampering, permission refusal and migration
python3 -m compileall -q syndicate-options-engine/operator_guard.py syndicate-options-engine/credential_vault.py syndicate-options-engine/main.py syndicate-options-engine/syndicate_kite_engine.py
```

Inspect/record open network listeners separately on the host (no configuration change):

```bash
sudo ss -ltnp
```

Never print `SYNDICATE_OPERATOR_TOKEN`, Kite credentials, or authorization headers in diagnostic output.

## Remaining non-TOTP backlog

| Priority | Control | Status |
|---|---|---|
| P0 | Legacy execution API + independent live-order admission guard | Implemented in draft; not validated/deployed; incompatible with live legacy engine |
| P0 | Legacy plaintext secrets and token leakage | Encrypted runtime vault and non-destructive staging authored; real migration, cryptographic key custody, recovery, legacy plaintext retirement and log verification remain NO-GO |
| P0 | Verify all real origin ports and tunnel routing | Open |
| P0 | Resource/tenant authorization negative tests | Open, overlaps PR #606 interfaces; integrate after MFA |
| P0 | Cloudflare login-rate rule deployment + false positive check | Operator-managed; account evidence needed |
| P1 | Cloudflare Access on privileged routes with callback exemptions | Not implemented; route map required |
| P1 | Centralized audit/alerts for admin/broker anomalies | Source already logs API mutations; end-to-end delivery unverified |
| P1 | Dependency, code and secret scanning enforcement | Existing Dependabot configuration and CI audits found; actual current execution/enforcement not verified |
| P1 | CSRF/session/cookie protections on all supported clients | PR #606 integration/review required |
| P1 | Independent authenticated penetration/abuse tests | Pending |

No claim is made that this branch completes all security tasks.
