# Panel loop

A wall-mounted tablet shows a Home Assistant panel: one HTML page, no framework, built for an old Safari. The
page records how it is used (taps, sheet opens, first-render time, errors, reconnects) and sends a batch every 30
minutes over its existing websocket. An hourly job on a home computer does the rest.

## The loop

1. **Pull.** Copy the telemetry out of the Home Assistant recorder, read-only.
2. **Analyse.** Plain Python, no model, turns 14 days of telemetry into ranked GitHub issues with counts as
   evidence. No model ever sees raw telemetry.
3. **Build.** At most one build a day, daytime only, never while a canary runs. A low-cost model works on one
   issue in its own worktree. The loop, not the model, commits, gates, pushes and deploys.
4. **Gate.** The diff may touch three paths only, must add a release note, and must not contain a secret-shaped
   string ([gates.py#L12-L27](https://github.com/petekaik/bounded-home-agents/blob/50ac059ee952a038addedf7f6ac6ab3ac3bf49e5/panel_loop/gates.py#L12-L27)). Then `checks.sh` runs lint (size budget,
   Safari deny-list, no external origins) and a headless render test on three viewports.
5. **Canary.** The build goes to the second tablet only. Each hour it is judged against the same channel's
   previous 7 days ([gates.py#L53-L64](https://github.com/petekaik/bounded-home-agents/blob/50ac059ee952a038addedf7f6ac6ab3ac3bf49e5/panel_loop/gates.py#L53-L64)).
6. **Promote or roll back.** Bad: re-ship the previous release, close the PR, label the issue. Good after 24
   hours and 8 active hours: merge and ship to the live panel
   ([gates.py#L67-L73](https://github.com/petekaik/bounded-home-agents/blob/50ac059ee952a038addedf7f6ac6ab3ac3bf49e5/panel_loop/gates.py#L67-L73)). The live panel is watched the same way for another
   24 hours.

## Stop switches

- The builder cannot edit the loop or its gates: those paths are outside the allowlist, so budgets move only by
  a human commit.
- A usage-limit error from the model pauses the builder until a person runs `resume`. Nothing retries.
- Two rejected builds, or the model asking for help, label the issue for a person.
- A Home Assistant toggle silences every push from the loop.

## What happened

From the ledger, transcribed by hand from the private loop's state history ([ledger](https://github.com/petekaik/bounded-home-agents/blob/50ac059ee952a038addedf7f6ac6ab3ac3bf49e5/data/panel-loop-ledger.json#L4-L13)), 2026-11-21 to 2026-11-29:

| Builder PR | Outcome | Signal |
|---|---|---|
| 3 | Canary rollback | Reconnects 1.20/h vs 0.00/h. A false alarm: see below |
| 5 | Canary rollback | Reconnects 6.40/h vs 2.36/h |
| 11 | Canary rollback | First render 9424 ms vs 560 ms |
| 12 | Promoted, then live rollback | First render 1050 ms vs 536 ms |
| (13) | Rejected by gates, no PR | `checks.sh` failed |
| 14 | In canary at time of writing | |

No builder change has stayed live yet. The loop caught every regression it shipped, including one that only
showed on the live panel, and did it without a person in the path.

**False rollback.** The first rollback fired when the server restarted and both tablets reconnected together.
The fix: a reconnect another panel also saw within 60 seconds is not counted
([gates.py#L32-L34](https://github.com/petekaik/bounded-home-agents/blob/50ac059ee952a038addedf7f6ac6ab3ac3bf49e5/panel_loop/gates.py#L32-L34)), with a test
([test_gates.py#L30-L32](https://github.com/petekaik/bounded-home-agents/blob/50ac059ee952a038addedf7f6ac6ab3ac3bf49e5/panel_loop/test_gates.py#L30-L32)).
