# Extended PCR horizon routing

The landing now offers two distinct bounded research paths: the reviewed continuation universe sweep, or the existing operator-approved automatic plans filtered by explicit mode. The server only admits subsets of the existing immutable approved plan grant; the caller cannot inject symbols, entry rules, or execution authorization. BTST, expiry and dual routes reuse their existing separate evidence and session gates. UI exposes eligible mode/venue pairs without returning grant contents.

Scalp has a first-class stock capture panel and a directly loaded saved-result feed; new successful captures trigger a refresh. These remain historical callback research, not fresh chain cards. No automatic starts, new subscriptions, order activity, or live enablement. Active recording remains protected by the existing shared acquisition lease. The global regular-session check is conservative (both NFO and BFO); per-plan backend admission remains authoritative.

Limitations: approved plans must be provisioned. Full market scan still runs continuation only; no unified continuous live feed, historical six-principle data for scalp, or validated performance is asserted. Full application verification outstanding.

### Background BTST review

The scheduled adapter accepts the same operator-reviewed JSON list as
`STERLING_PCR_BTST_CONTEXT_GRANTS`. To rotate it during a session set
`STERLING_PCR_BTST_REVIEW_FILE` to an absolute path in a private directory.
With that setting a missing file or failed review blocks the mode. There is
no fallback to a previous environment review. The Sterling host uses
`~/.config/sterling/pcr-reviews/btst.json`. The operator should atomically
replace the entire list using a private regular file owned by the backend
user with mode 0600. Never commit this file or send its contents to a client.

Use the exact fields and scope documented in pcr-intelligence-20261203.md.
Use authenticated master tokens and a reviewed sector subset. Check scheduled
events through the next session's 09:45 IST cutoff. Keep the review timestamp
and both evidence IDs tied to the actual review. Never renew an old clearance
by updating its clock. Reviews expire after 30 minutes at most. A missing,
changed or expired review during any of the three samples prevents publication.
The background profile requires a consecutive trading day and an option
expiry strictly later than the next session. A Friday to Monday carry is
outside this profile. The mode never places orders.

### Board timing

The first observation may reduce five paired strikes to four or three only
when an outer pair lacks a reading. Preserve the nearest contiguous pairs,
require spot coverage, and freeze the resulting set for all observations.
A smaller basket changes which open interest is aggregated. Later gaps
require whole-family reacquisition. Each final batch has its own decision
clock. The UI applies the original 30-second quote limit to each card.

### Exchange deliveries for scheduled BTST

The private review path also accepts a normalized exchange delivery from an
authorized publisher. This is a Sterling import format. It is not a public NSE
or BSE API. Only use a publisher authorized for the underlying data that verifies
completeness, source timestamps, index membership and coverage through exit.
Do not build it from RSS headlines or a list of tradable symbols.

The root JSON object has schema `sterling-btst-exchange-v1` and a
`deliveries` array. Include exactly one entry per supplied index.

- `index` and `exchange` must be NIFTY/NSE or SENSEX/BSE. Include a source
  delivery identifier in `source_id` and the reviewed comparison sector in
  `sector`. Use exact Kite cash symbols without exchange prefixes.
- `membership` has `effective_date` (YYYY-MM-DD in India), `complete` (boolean)
  and `rows` (50 or 30 unique symbol and sector objects). All members must
  resolve uniquely to the current authenticated Kite cash master.
- `calendar` has `asof_ms`, `from_ms`, `through_ms`, `complete` (boolean),
  `scope` equal to `index_and_all_members`, `count` and `events`. Each event
  has `symbol`, `start_ms` and `end_ms`. Use the index name for index events,
  or * for market-wide events. Timestamps are Unix milliseconds. Treat undated
  times on known dates as the entire local day. Do not assert complete coverage
  for missing records, failed requests or a partial calendar.

A matching authorization is required independently of the file. Any overlapping
event blocks the evaluation. Rotating a file during a scan invalidates that
scan's review. The next scheduled evaluation loads the new file. No subscription
or web scraping is performed. Existing reviewed lists remain supported.

### Optional free BTST reference checks

Set STERLING_PCR_BTST_PUBLIC_CHECKS=1 for automatic public checks on BTST status and NFO or BFO sweeps.
Each worker shares an in-memory result for 15 minutes and retries failures after five minutes.
Only fixed public URLs are requested. No Kite symbols, quotes, tokens or account identifiers are sent.
[India API](https://api.dharun.dev/docs/indices) supplies the 50-member list published by NSE Indices Limited.
Nifty is a trademark of NSE Indices Limited. The list must be at most seven days old and match the Kite NSE cash master during discovery.
[ekdost-nse-data](https://github.com/SandeepMandhan/ekdost-nse-data) supplies board meetings and ex-dates.
Status and rows use one commit and require both event types and an update within four days.
These display limits permit weekend reference checks. Neither feed establishes current membership or
complete overnight event coverage. Existing reviewed BTST requirements still apply.

The dated SENSEX reference combines the [September list on pages 38–39](https://portal.amfiindia.com/spages/6846.pdf#page=38)
and [December 21 reconstitution](https://www.bseindices.com/Downloads/MediaRelease/Reconstitutionofindices20112026_20262011.pdf).
It expires January 20, 2027 IST. Review new disclosures before replacing it.
The BFO scan checks all 30 symbols against the BSE cash master and flags known issuer
events from the shared NSE calendar through the next BSE session. This does not cover
BSE-only disclosures, index changes or unreported events. Public checks never authorize a signal.

### Account opt-in for partial overnight research

STERLING_PCR_BTST_PARTIAL_SCOPE is the exchange adapter digest of the owner and account pair.
It requires current BTST enrollment, enabled public checks and an absent configured private
review file. Any existing private file takes precedence, including invalid or expired reviews.
Known member events on either date block the public path. Unknown events remain explicitly
unverified. No through-time is asserted. Every other candidate check applies, including
fresh quotes for the full reference basket, Financial Services sector breadth (India API industry),
VWAP, scenarios, spread and entry economics. Public membership is indicative.
The compact saved and current cards carry the warning. Replay remains strict.
Remove the opt-in to restore mandatory reviewed clearance for all new scans.

### Scheduled observations

Scheduled NIFTY and SENSEX Expiry, Dual and BTST use up to five nearest strike pairs
from the selected listed expiry. The first spot determines the set before requesting
option prices. All three readings require that set, including both sides. The OI and
concentration comparisons therefore describe this local basket. Other readers keep their
existing universes. Expiry and Dual require a same-day listing and enough time for
three reads in the 12:30–15:15 IST entry window.

Scheduled Scalp uses existing full-mode subscriptions. Within the bounded transient
capture it selects the first option callback after each distinct cash exchange second,
ending at the third sample. All intervening frames remain subject to sequence and source
validation. No later retry within a capture, new subscription, tick storage or order.
The application log records eligibility, failed check names and completion by mode.
