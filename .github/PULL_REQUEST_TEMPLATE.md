## Change explained simply

Describe the change for someone who uses Sterling but does not work on its code.

**User summary:** (one or two sentences explaining exactly what changed, without technical jargon)

**What changed**
- (specific behavior or safeguard that changed)
- (another real change, if applicable)

**Why it matters:** (the concrete benefit or operational purpose; say "maintenance only" if there is no visible feature change)

## Evidence and safety

**Verification performed:** (exact tests or manual steps actually completed; do not claim unrun checks)
**Outstanding limitations:** (unknown behavior, environmental blockers, incomplete tests)
**Trading safety impact:** (confirm whether this affects execution, data, permissions, or the release manager)

## Temporary process exceptions (when applicable)

**Manual independent review:** `OWNER WAIVER ACTIVE` until expressly revoked;
do not state an independent review was completed unless it was.

**GitHub Actions CI/CD billing incident:** `ACTIVE / RESOLVED / UNKNOWN`.
During the owner-directed billing exception, list GitHub-hosted CI/CD checks
as `NOT RUN / BILLING-BLOCKED` only when supported by actual evidence;
otherwise use `UNVERIFIED`. Record local tests, build/typecheck evidence,
release compatibility verification, and missing checks separately.
Required GitHub checks/approvals and production safety gates are **not**
waived. A merge does not prove publication.

## Changelog publication requirement

The installed app creates its history from the committed first-parent Git log, not directly from GitHub PR descriptions. For a squash merge, **copy the following fields into the final squash commit body** so the in-app Changelog can show them:

```text
User summary: <one or two plain-language sentences>
User detail: <specific recorded change one>
User detail: <specific recorded change two>
Why it matters: <documented benefit, or "maintenance only">
```

Up to four `User detail:` lines are supported. Keep all claims factual and exclude credentials, access tokens, private URLs, and personal data. If the evidence is insufficient, explicitly say what is unknown rather than inventing a result. The release page will still link to this original PR.
