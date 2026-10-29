# Sterling TV: XMLTV EPG integration and mobile release notes (29 Oct 2026)

## Upstream assessment

Reference: https://github.com/iptv-org/epg (public-domain project source).
The upstream project is a **guide generator**, not a hosted public EPG API. It uses `epg-grabber`, site-specific scrapers, XMLTV channel IDs (the same `tvg-id` convention used in M3U) and writes `guide.xml` / `guide.xml.gz` (also supports JSON). As inspected on 2026-10-29, its `GUIDES.md` shows zero verified available hosted guides. Do not claim the GitHub repository itself hosts the listings.

The app therefore consumes a generated XMLTV output rather than bundling the upstream crawler, its substantial npm dependency tree or cron jobs in the mobile browser.

## Source selection and provenance

- The initial community-source default is `https://m3u-edit.com/epg-source.php?file=IN1.xml.gz`. **m3u-edit.com is a separate third-party service, not the iptv-org/epg GitHub project**. Its public guide index listed an India XMLTV feed (IN1.xml.gz) updated 2026-10-28, but actual backend fetch, channel matching, licensing and reliability remain **unverified** against the deployed Sterling server.
- Set `STERLING_TV_EPG_URL=https://YOUR-TRUSTED-PROVIDER/guide.xml.gz` in the **backend host environment** to use a self-generated `iptv-org/epg` output or another compatible XMLTV provider.
- Set `STERLING_TV_EPG_URL=off` to disable automatic feed acquisition. Never commit passwords, provider credentials, or signed URLs into repository source.
- Check third-party data rights and broadcaster attribution before distributing the resulting listings.

## Integration

```text
M3U #EXTINF tvg-id + selected TV channel
                 |
                 v
Opaque TV iframe -- bounded postMessage --> Sterling parent
                 |                       (no bearer crosses to iframe)
                 v
Authenticated read-only /api/v1/media/tv/epg?channel_id=...&name=...
                 |
                 v
Backend EPG adapter: explicit HTTPS source + public DNS/IP
  -> 12 MiB max download -> 64 MiB max XMLTV inflate
  -> reject DTDs/entities, redirects, private addresses
  -> 6-hour in-process cache, 5-minute error retry, bounded 24-hour stale fallback
  -> exact channel ID; otherwise unambiguous exact display name
  -> up to 40 programmes within the next 48 hours
                 |
                 v
Small timezone-local mobile guide dialog
  - ON NOW, title, start/stop, available description
  - no video/source restart, no full catalogue rendering
  - honest unsupported, unmatched, empty and network-error states
```

Notes: exact metadata matching has priority; identical names across multiple guide IDs remain unmatched unless a valid tvg-id resolves them. Neither the M3U nor the EPG catalogue guarantees all streams are covered.

## Related mobile corrections on same branch

- Frontend-owned Delisted shortcut is installed beside Surprise even if the backend HTML template has not been restarted.
- Compact Delisted / Available tabs with search, per-item Check/Delist/Restore, full scan and automatic-check settings.
- Programme guide now uses a dedicated modal rather than the legacy heavy feature-sheet rendering path.
- Mobile search has a visible Back action within its overlay, smaller suggestions/recently played/picks and per-experience color variables.
- Repeated entrance animation is disabled while the TV player is expanded.

## Release gates

**Not yet certified:** direct running-device validation, production backend deploy, actual EPG feed fetch, EPG population against representative `tvg-id` values, all UI responsive devices, mobile video playback, and backend/test suites.

Run on a healthy environment:
- `backend/.venv/bin/python -m pytest backend/tests/test_tv_epg.py backend/tests/test_media_health.py -q` from repository root (or equivalent configured pytest environment).
- `cd frontend && npm run build`; targeted Playwright media test suite.
- Validate captured media iframe EPG request against the actual authenticated route, plus no auth leakage to iframe and no broker writes.
- Check `./sterling.sh status`, `release_commit`, `release_stale`, and `release_error` before claiming the mobile Cloudflare URL has changed.
- **Frontend publisher does not deploy backend Python.** The EPG API adapter must be deployed through an authorized backend release/restart separately from atomic static frontend publication. Never restart the trading backend, change Kite access or flip trading authority merely to publish TV UI.

Playback must remain functional when EPG is absent or stale.
