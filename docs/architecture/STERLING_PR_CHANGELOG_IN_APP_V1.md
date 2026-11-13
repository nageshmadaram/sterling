# Sterling PR changelog presentation — release candidate amendment

Date: 2026-11-13. Proposed for draft integrated PR #644. **Not installed or deployed.**

## User experience

In Sterling → Workspace → Pull Requests, each GitHub PR now has an optional **Full PR changelog** disclosure within its description cell. It displays the complete retrieved GitHub PR body as plain, line-preserving, accessible, React-escaped text. Search matches both title and body. The disclosure contains an explicit notice that the PR description is a **proposal, not deployment evidence**. The GitHub PR link remains available independently.

This is distinct from Sterling → Release notes: that separate page is generated from *installed* Git commit history and must not display draft PRs as installed features. The two views are intentionally not conflated.

## Data contract

The existing permitted `GET /api/v1/ops/pull-request-report` includes optional `body` (`string|null`) and `body_truncated` (`bool`) per PR. They are copied from the existing GitHub `/pulls?state=open` listing; no extra GitHub calls, new host, stored access token or cross-tenant data source is added. `body` is limited to 65,536 characters. A truncated response displays an explicit warning and points the reader to the canonical GitHub PR link; it never declares completeness. Missing or malformed bodies yield `null` with no implied changelog.

The frontend validates the optional fields and uses **React text nodes**, not HTML interpretation, `dangerouslySetInnerHTML`, dynamic remote scripts, or third-party Markdown HTML. Raw GitHub Markdown syntax is preserved verbatim, including headings/tables and original line breaks. The expanded content is scrollable on mobile to avoid overwhelming the PR table.

## Acceptance and release

- 39 selected backend regression tests passed, including PR body preservation, explicit truncation, malformed body rejection, Kite preference and Telegram polling ownership.
- 21 selected UI/release tests passed, including multiline preservation, searches, escaped malicious-looking text, truncation warnings, immutable build-release manifest behavior and stale-report behavior.
- TypeScript compilation and frontend production build passed.
- Actual production backend and frontend, public PR report permissions, end-user rendering and old-binary compatibility remain unverified. Do not merge to a production auto-publisher without the independent broker/Telegram release gates required by PR #644.

No Kite account, Telegram bot, production database, API key, token, broker order, host service or deployment was changed as part of this source-only amendment.
