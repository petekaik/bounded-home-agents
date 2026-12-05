# bounded-home-agents

Two agents run parts of one home. Each works inside limits a person set in code, and each limit is a line you
can point at. A model proposes; plain code decides whether the proposal may touch the house.

- **Panel loop.** A wall-panel web page that improves itself. An hourly job turns usage telemetry into issues, a
  low-cost model builds one small change a day, gates reject unsafe diffs, a canary panel runs the build for
  24 hours, and a bad signal rolls it back without a person. [docs/panel-loop.md](docs/panel-loop.md)
- **Mona.** An operator agent for Home Assistant. She reads state, tunes labelled settings within their limits,
  switches lights and blinds on request, and never touches locks, the alarm or heating.
  [docs/operator-agent.md](docs/operator-agent.md)

## Gated autonomy

| What the agent wants | What stops it | Enforced at |
|---|---|---|
| Edit any file | Builder diff may touch three paths only | [gates.py#L12-L27](https://github.com/petekaik/bounded-home-agents/blob/50ac059ee952a038addedf7f6ac6ab3ac3bf49e5/panel_loop/gates.py#L12-L27) |
| Ship a secret | Secret-shaped strings reject the diff | [gates.py#L13](https://github.com/petekaik/bounded-home-agents/blob/50ac059ee952a038addedf7f6ac6ab3ac3bf49e5/panel_loop/gates.py#L13) |
| Ship a regression | Canary verdict: new JS error, reconnect spike, slower first render | [gates.py#L53-L64](https://github.com/petekaik/bounded-home-agents/blob/50ac059ee952a038addedf7f6ac6ab3ac3bf49e5/panel_loop/gates.py#L53-L64) |
| Promote early | 24 h and 8 active hours before promotion | [gates.py#L67-L73](https://github.com/petekaik/bounded-home-agents/blob/50ac059ee952a038addedf7f6ac6ab3ac3bf49e5/panel_loop/gates.py#L67-L73) |
| Unlock a door | Only lights and covers are controllable; `mona_never` refused | [house_tools.py#L76-L86](https://github.com/petekaik/bounded-home-agents/blob/50ac059ee952a038addedf7f6ac6ab3ac3bf49e5/mona/house_tools.py#L76-L86) |
| Change any setting | Only helpers labelled `mona_tunable`, within their own min and max | [house_tools.py#L53-L72](https://github.com/petekaik/bounded-home-agents/blob/50ac059ee952a038addedf7f6ac6ab3ac3bf49e5/mona/house_tools.py#L53-L72) |
| Read the whole API | Reads are a fullmatch allowlist of state and history paths | [house_tools.py#L16-L19](https://github.com/petekaik/bounded-home-agents/blob/50ac059ee952a038addedf7f6ac6ab3ac3bf49e5/mona/house_tools.py#L16-L19) |
| Hold the token | Token lives only in the tools container | [compose.yml#L5-L19](https://github.com/petekaik/bounded-home-agents/blob/50ac059ee952a038addedf7f6ac6ab3ac3bf49e5/mona/compose.yml#L5-L19) |

## Who does what

Home Assistant runs the house; Mona reads it, reviews it and proposes. Where both touch the same thing, Home
Assistant keeps a fallback that works without her.

| Area | Home Assistant | Mona |
|---|---|---|
| Lights, blinds, scenes | All automations | Switches lights and blinds only when asked |
| Locks, alarm | All of it | No tool reaches them |
| Floor heating | Applies the plan; own price rules when the plan is stale | Learns the floor, plans the cheapest slots ([case](docs/case-floor-heating.md)) |
| Settings | Holds every threshold, with its own min and max | Tunes only thresholds labelled for her, within those limits |
| Voice | Matches commands locally, first | Answers everything else ([voice](docs/voice.md)) |
| Health | Alerts on offline devices and panels | Daily and weekly reviews of performance, network and presence; reports and proposes |
| Changes to the house | A person reviews and deploys | Writes proposals; never deploys |

## Results so far

| Measure | Value | Source |
|---|---|---|
| Builder PRs opened, 9 days | 5, plus 1 build rejected by gates before a PR | [ledger](https://github.com/petekaik/bounded-home-agents/blob/50ac059ee952a038addedf7f6ac6ab3ac3bf49e5/data/panel-loop-ledger.json#L4-L12) |
| Canary rollbacks | 3 (2 reconnect spikes, 1 first render 9424 ms vs 560 ms) | [ledger](https://github.com/petekaik/bounded-home-agents/blob/50ac059ee952a038addedf7f6ac6ab3ac3bf49e5/data/panel-loop-ledger.json#L5-L7) |
| Promoted, then rolled back on the live panel | 1 (first render 1050 ms vs 536 ms) | [ledger](https://github.com/petekaik/bounded-home-agents/blob/50ac059ee952a038addedf7f6ac6ab3ac3bf49e5/data/panel-loop-ledger.json#L8) |
| Event-loop stalls before the fix | 10 probes of 6 to 24 s in 150 s | [stalls](https://github.com/petekaik/bounded-home-agents/blob/50ac059ee952a038addedf7f6ac6ab3ac3bf49e5/data/event-loop-stalls.json#L3-L11) |
| Event-loop latency after, 72 h | p50 1 ms, p95 8 ms, p99 57 ms over 46,971 pings | [stalls](https://github.com/petekaik/bounded-home-agents/blob/50ac059ee952a038addedf7f6ac6ab3ac3bf49e5/data/event-loop-stalls.json#L13-L18) |

The ledger and the stall data are transcribed by hand from the private system's state history and logs, so they record what happened but cannot be checked against the original here.

One of the three canary rollbacks was a false alarm, and that is part of the record: the server restarted under
both panels at once. The fix counts a reconnect only if the other panel did not see one within a minute
([gates.py#L32-L34](https://github.com/petekaik/bounded-home-agents/blob/50ac059ee952a038addedf7f6ac6ab3ac3bf49e5/panel_loop/gates.py#L32-L34)).

## Cases

- [Dusk blinds: an agent's diagnosis, reviewed and corrected](docs/case-dusk-blinds.md)
- [Event-loop stalls: finding what froze every switch press](docs/case-event-loop-stalls.md)
- [Floor heating: a learned thermal model buys the cheap hours](docs/case-floor-heating.md)
- [Voice: which speech-to-text fits Finnish home commands](docs/voice.md)

## Run the checks

```
python3 panel_loop/test_gates.py
python3 mona/test_house_tools.py
python3 mona/floor_planner.py
python3 mona/perf_tools.py
```

## Not published

- The private home repository, the house configuration, entity names, network details and telemetry.
- The panel page itself and its render tests, which describe the home.
- Heating cost delta: the planner started on 2026-11-29 and has too few days to compare.
- Mona's prompts, skills and conversation logs.

Extracts here are rewritten from the private code with names and paths replaced; the logic is unchanged.
