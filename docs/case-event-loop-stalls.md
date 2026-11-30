# Case: event-loop stalls

**Symptom.** A light took 1 to 2 seconds to respond, at random: often instant, then suddenly slow. It was the
same from the phone app and a laptop browser.

**Measure first.** A curl probe every 0.5 seconds against the API for 150 seconds: 10 probes took between 6 and
24 seconds ([stalls](https://github.com/petekaik/bounded-home-agents/blob/50ac059ee952a038addedf7f6ac6ab3ac3bf49e5/data/event-loop-stalls.json#L3-L11)). Home Assistant runs one event loop; anything that
blocks it delays every switch press.

**Find the jobs.** Turning on asyncio debug logs every callback that held the loop. Two showed up: a vacuum map
extractor blocking about 10 seconds every 20, and a presence collector pulling a full device dump of about 1.5 s
every 30. The profiler is now a tool Mona can run herself
([perf_tools.py#L140-L155](https://github.com/petekaik/bounded-home-agents/blob/50ac059ee952a038addedf7f6ac6ab3ac3bf49e5/mona/perf_tools.py#L140-L155)).

**Fix.** The map extractor's blocking calls moved to an executor thread, and it only updates while the vacuum
is cleaning. The collector asks for the few devices it needs instead of all of them: 43 ms instead of about 4 s.
Right after, the same curl loop ran 161 probes with none over 300 ms.

**Keep it fixed.** The latency prober pings the event loop every 5 seconds and stores the round trip
([perf_tools.py#L29-L56](https://github.com/petekaik/bounded-home-agents/blob/50ac059ee952a038addedf7f6ac6ab3ac3bf49e5/mona/perf_tools.py#L29-L56)). Over the 72 hours ending 2026-11-30: 46,971 pings, p50
1 ms, p95 8 ms, p99 57 ms, max 9076 ms, and 140 pings (0.3 %) at or over 300 ms with no regular period
([stalls](https://github.com/petekaik/bounded-home-agents/blob/50ac059ee952a038addedf7f6ac6ab3ac3bf49e5/data/event-loop-stalls.json#L13-L18)). A regular period would point to a polling job; none is left.
Mona reviews these numbers every morning against a target of p95 under 50 ms and p99 under 150 ms.

The before and after use different probes (curl every 0.5 s, websocket every 5 s), so the comparison is about
the stall pattern, not a single percentile.
