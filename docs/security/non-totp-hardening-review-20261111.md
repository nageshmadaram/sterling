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
- Redacts Kite redirect URLs and additional exception text in legacy broker OAuth, startup, market-data worker, configuration and auto-token logs; some third-party failure paths still require end-to-end evidence. Adds `Cache-Control: no-store`, no-sniff, frame-denial and no-referrer headers to legacy responses.
- Sets the legacy `.env.runtime` file mode to 0600 before persisting credentials and refuses symlink redirection. At startup, only private user-owned 0600 regular files can be read; only explicit Kite key names load, and the service environment takes precedence. A file cannot redefine `PAPER_MODE` or `SYNDICATE_OPERATOR_TOKEN`. The file **still contains plaintext broker credentials**; this is not encryption.
- **Defense in depth against independent broker order placement:** the standalone runtime refuses startup or background worker admission unless `PAPER_MODE=true`, and `KiteOrderRouter` itself refuses construction with `paper_mode=False`. The canonical Sterling execution pipeline is unchanged.
- Security-focused isolated unit tests in `syndicate-options-engine/tests/test_operator_guard.py`; they require no broker/network connection.

## REQUIRED before any deployment

1. Confirm whether the legacy server is launched or reachable via Cloudflare, gateway routing, Docker, or an externally bound port. If unused, disable exposure and avoid starting a second trading engine.
2. Confirm the canonical trading safety gates remain OFF and SAFE_MODE engaged. Do not enable live trading or clear safety faults.
3. Replace legacy plaintext broker-secret persistence with an approved encrypted credential service and test migrations and decryption/backup recovery. Do not delete existing credentials before verified migration.
4. Verify all remaining OAuth/third-party exception paths and prove tokens never reach API responses, browser storage, logs or frontend state. Update dependent UI and acceptance tests.
5. Integrate an authorized first-party session or a reviewed token flow into the legacy UI. As written, authenticated API calls from the old HTML cannot work until they supply the bearer token. Never embed the bearer token in frontend JavaScript, public environment files, URLs or local storage.
6. Verify emergency square-off capability through an independently authenticated route. The new guard intentionally restricts `/kill-switch`, and the paper-only gate deliberately disables this standalone server for existing live portfolios; **do not deploy without a proven and independently authorized emergency exit and broker exposure reconciliation**.
7. Replace or adapt health checks because operational `/health` now requires authorization and currently discloses sensitive account information.
8. Run isolated unit tests, full backend regressions, browser/mobile acceptance, dependency scanning, credential-leak scanning and an independent security/risk review. Static source inspection alone does not certify correctness.
9. Verify network isolation: backend and legacy engine bind only to loopback/private interfaces, no exposed Uvicorn debug ports, and Cloudflare routes only the intended gateway.
10. Record release SHA, test evidence and rollback plan; keep the PR in draft until checks and compatibility gates pass.

## Verification commands (non-trading)

From the repo root:

```bash
python3 -m unittest discover -s syndicate-options-engine/tests -p 'test_operator_guard.py' -v
python3 -m compileall -q syndicate-options-engine/operator_guard.py syndicate-options-engine/main.py syndicate-options-engine/syndicate_kite_engine.py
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
| P0 | Legacy plaintext secrets and token leakage | Browser storage and response echo addressed in draft; plaintext file persistence and other logs remain open |
| P0 | Verify all real origin ports and tunnel routing | Open |
| P0 | Resource/tenant authorization negative tests | Open, overlaps PR #606 interfaces; integrate after MFA |
| P0 | Cloudflare login-rate rule deployment + false positive check | Operator-managed; account evidence needed |
| P1 | Cloudflare Access on privileged routes with callback exemptions | Not implemented; route map required |
| P1 | Centralized audit/alerts for admin/broker anomalies | Source already logs API mutations; end-to-end delivery unverified |
| P1 | Dependency, code and secret scanning enforcement | Existing Dependabot configuration and CI audits found; actual current execution/enforcement not verified |
| P1 | CSRF/session/cookie protections on all supported clients | PR #606 integration/review required |
| P1 | Independent authenticated penetration/abuse tests | Pending |

No claim is made that this branch completes all security tasks.
