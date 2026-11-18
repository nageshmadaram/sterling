# Native broker login follow-up

Todo ID: 2d381f8d0a90

User summary: Use the public Sterling callback address and retire stale broker sign-in links.
User detail: Native OAuth prefers its explicit public origin, then the configured named Sterling hostname. A named deployment no longer silently returns broker consent to localhost.
User detail: Prepared sign-in links are bound to account revision and a maximum ten-minute lifetime. Permission removal, disconnects, changed credentials and newer attempts hide old links.
User detail: Unsaved app key/secret and token fields are cleared when the account revision, session status or broker permission changes.
Why it matters: Public-host login can complete at the intended Sterling address, and revoked or expired attempts stop appearing usable.

The named-host fallback is operator configuration, not a request-header inference.
Existing HTTPS, user-info/path/query/fragment rejection, state/cookie binding,
profile/client matching, one-use callbacks and final session/grant revision checks
remain in force. Account permissions and broker credentials are not migrated.

Verification: 1. Configure only STERLING_CLOUDFLARE_HOSTNAME=https://sterling.example;
the Upstox callback must be https://sterling.example/api/v1/brokers/oauth/upstox/callback.
An explicit native origin takes precedence, and invalid configured origins fail.
2. As a granted regular user, prepare broker login. The continuation survives its
matching pending-revision refresh. Disconnect, revoke, rotate credentials, begin
a newer attempt or let it expire; the old continuation disappears.
3. Edit an app secret, revoke access and refresh. Sensitive drafts and the editor
must disappear. Verify Dhan token/history and owned saved research remain usable.

Validation:70 native login/security/research/history backend tests passed.
24 broker UI and SDL tests passed using isolated copies of dependencies whose
package-lock checksum matches this candidate. TypeScript and production build
passed. Four targeted browser journeys passed across runs: Upstox phone login/research,
Dhan phone history, FYERS login and grant revoke/restore. Controlled release
readback remains pending.
Initial browser/build attempts used stale/incomplete dependencies and failed before
browser launch or media build; those logs are retained. The first full Upstox phone
journey hit its unchanged30second timeout under concurrent build work;3 other
journeys passed. The quiet repeat passed in18.5seconds. The combined run was3passed/1timeout,
followed by1passed; this is not a single clean matrix run.

Dhan's current [option-chain](https://dhanhq.co/docs/v2/option-chain/) and
[streaming](https://dhanhq.co/docs/v2/live-market-feed/) contracts were rechecked:
no independent OI observation clock is specified. Historical OI remains supported;
live verified OI capture cannot be enabled by substituting receipt time or LTT.
FYERS research remains deferred under the Upstox/Dhan priority.

Delivery status: Local candidate only; not yet merged or deployed. Production
remains da3547808. A controlled restart still requires readable broker inventory,
existing SAFE_MODE/HALTED controls and a proved rollback backup. The user has
reported reconnecting Sterling Kite; verification is pending backup completion.
The Sravya connection was identified as dummy by the user; no credential deletion
or synthetic reclassification is authorized by this source change.
