# Sterling MFA release source/runtime reconciliation and evidence

## Correct scope

`release_stale` is a runtime/source mismatch signal, not an arbitrary field to clear. Running source and published static assets have separate authorities. The read-only operator command `scripts/mfa_release_evidence.py` checks (1) source candidate ancestry, (2) running backend health SHA vs supervisor status, (3) local and public gateway published SHAs, (4) local/public `sterling-build.json`, (5) changed backend source paths. It emits SHA-only observations and cannot restart, deploy, change keys, enable trading or modify safe-mode state.

**Observed repository delta** from running `258dbe8b3a9eadfb6d52dfb5791bfd547d157e8a` to reviewed `cbeb63adbe34eb8ad3cc2a2c37cf4cbcb272845e`: both `backend/app/media_templates/radio.html` and `backend/app/media_templates/tv.html` changed. These are backend runtime files. Consequently a generic frontend-only deployment of the full candidate does **not** prove runtime equivalence. The canonical manager's immutable source-proof gate must remain enforced.

The earlier public TOTP challenge probe verified the Node gateway fix, while backend/frontend `258dbe8b3a9e` remained matched. Do not confuse a gateway-code restart with immutable frontend publication. Don't change historical SHAs, edit release manifests, spoof source-identity fields, or skip broker safety checks to make a dashboard green.

## Operator read-only evidence collection

```bash
cd ~/Sterling
python3 scripts/mfa_release_evidence.py --expected-ref origin/main \
  --archive-dir "$HOME/Sterling/.runtime/release-evidence"
```

The command normally exits nonzero while source parity is blocked but still saves the SHA-only report with 0600 permissions. It requires local backend port 8000, gateway port 5180 and the canonical HTTPS host `https://www.sterlinghq.me`. Network uncertainty remains `BLOCKED`, never `PASS`. Archiving only proves the report was saved, not independently approved or externally backed up.

## Reconciliation sequence

1. Independently review every backend source change since the running immutable SHA, including media-template changes. Either ship a controlled coordinated backend/frontend release or defer these changes to a separate reviewed candidate. Do not relabel the runtime backend SHA.
2. Recheck current broker account inventory, no Sterling-managed positions or unresolved intents, absence of unmanaged/owned automation, SAFE_MODE and durable HALT, and a fresh exact-running-SHA full backup with isolated restore immediately before the controlled backend restart. The old maintenance gate pass is historical and not a blanket authorization.
3. Verify strong existing MFA keys and offline recovery custody. Do not rotate keys just to complete an upgrade. Secure admin enrollment and all client flows must be accepted before disruptive token invalidation.
4. Record immutable rollback source and UI, run the canonical maintenance deployment only when every gate passes, verify the new backend's exact health SHA and safety state, then publish the compatible immutable UI using the canonical publisher.
5. Re-run the report. Accept `release_source_parity=VERIFIED` only when local/public gateway and assets match the running backend and candidate SHA, the source ancestry is proved and no source-delta blockers remain. Independent trading authorization and physical-device tests remain **separate** requirements.

This report cannot itself certify real-user MFA, device builds, backups, external key custody, broker exposure, or CI; report those evidence categories as not checked until separately verified. Production trade routing stays blocked.
