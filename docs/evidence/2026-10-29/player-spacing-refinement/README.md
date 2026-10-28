# Compact player composition — 29 October 2026

Supersedes the earlier reference-layout refinement after the user reported that
its bottom-pinned controls left disproportionate empty space.

Radio uses a larger centered square cover (up to 78vw, bounded by screen height)
with the station name and real frequency. Its title and playback controls form
one group with balanced outer margins. TV reserves the actual 16:9 video height,
then places its title 24–40px below the video; an expanding spacer no longer
separates them. Discovery still starts below the first player screen. Existing
playback, Surprise, menus, Light/Dark, clipping and landscape behavior remain.

Evidence: six final browser checks cover portrait artwork/control proportions,
short-screen fitting, landscape controls, clipped corners, Surprise, centered
play glyphs and scroll-only recommendations. Thirty runtime/export tests pass;
a final standalone-regeneration check also passes. Production build log included.
Sixteen Light/Dark screenshots include 320×568, 393×844 and 600×844 plus real
native playback of controlled WAV/HLS fixtures. The earlier full 41-journey run
is retained in `../player-artwork-refinement/browser.log`; this final CSS
refinement was checked with the six focused browser journeys.

Controlled Chrome measurements: radio 10 samples, median 68.2ms/P95 138.1ms;
TV 10 samples, median 121.2ms/P95 167.3ms. These measure local decoding in browser
emulation, not physical-phone/broadcaster/network startup. Physical-phone
approval and the user-deferred push checks remain pending.
