# India market-date futures rollover

To-do: 860594561084. Branch: fix/research-india-rollover-20261117.
Base main: 46dc845d1b150d08404d5143c8f7c672c1001569.
Candidate only; no merge, deployment or independent release acceptance.

A source negative control reproduced four failures on unchanged current main:
identical successful refreshes retained an expired nearest future, an open
universe did not roll without a request, a delayed Flow capture survived the day
change, and returning from paused manual payoff retained the expired universe.
Eight existing pane tests passed. React Query preserves object identity for
identical JSON; the memo depended on payload identity, not the India market date.

The universe now takes an explicit Asia/Kolkata date and includes it among memo
dependencies. Active research updates its existing clock every 30 seconds,
including All F&O and Flow. Focus and visibility changes update the clock after
browser suspension. Any other render also evaluates the actual current date.
The expiry day remains eligible through that India calendar day, as before;
this does not introduce exchange settlement-time assumptions. With no render,
resume or interaction, foreground rollover is detected within the 30-second
clock interval. Timers/listeners clean up on screen changes, disable and unmount.

The market date also keys the breadth and Flow capture scopes. Changing the day
unmounts the old temporary observations and revokes their request generations;
a late response cannot become the new day's baseline or completed breadth batch.
Recomputation makes no broker request and does not certify refreshed master data.
A previously loaded broker master may still lack newly listed contracts: its
existing coverage description remains limited to that returned master.

The manual payoff workbench and Classic data paths are unchanged. No backend,
API contract, risk-control, execution, credential or trading-history change.
PR690's stricter master/account admission remains a separate unreviewed draft;
this independent branch does not include or claim those additional protections.

The unchanged upstream Administration test still expected the old Telegram title
and bot-first screen on this base. A focused negative control reproduced one
failure with sixteen passes. Reuse PR690's fixture correction: verify current
review-first navigation, explicitly open Bot connections, retain administrator
checks, and assert no configuration writes. No production bot/auth change.

User verification: in an isolated candidate with synthetic expiry-day masters,
load Extended > Options Intelligence > All F&O before India midnight. Keep the
screen open through the next clock tick; expired nearest futures disappear and
next-expiry contracts appear without a request. Refresh identical JSON and
confirm no regression. Resume a suspended tab, and return from manual payoff,
after a day change. Start a Flow baseline or breadth batch before rollover and
resolve it afterward: old observations must not reappear, and the next manual
request must use the newly eligible contracts. Repeat in both themes at
320/375/768/960/1440 pixels. These fixtures do not certify real provider/device
acceptance. Actual check results belong in the PR and external evidence.
