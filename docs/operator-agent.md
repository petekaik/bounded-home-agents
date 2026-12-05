# Mona, the operator agent

Mona runs on Hermes Agent in a container on the home NAS. She answers questions about the house, reviews its
performance on a schedule, and proposes changes. Her reach into Home Assistant is a small set of tools, and the
limits on those tools are code, not instructions in a prompt.

## LLM services

- **Agent:** Hermes Agent, pinned by image digest, in a container on the home NAS. It answers in chat, in Home
  Assistant's conversation panel and by voice, and runs scheduled reviews (maintenance daily, performance daily
  and every 3 hours, network daily, Bluetooth presence weekly).
- **Models:** a low-cost open model on a paid cloud plan, with two other models on the same plan as an ordered
  fallback. Nothing from the house goes to a free tier.
- **Inside Home Assistant:** a small shim makes the agent look like a local Ollama server, so Home Assistant's
  built-in Ollama integration uses Mona as a conversation agent without a custom integration.
- **Voice:** in Mona's voice pipeline, commands go to Home Assistant's own local intent matcher first and
  everything else to Mona; she answers with a Finnish neural voice. Speech-to-text is still the phone's own; the
  measurement chose Whisper small with the home's names as the replacement ([voice](voice.md)), not yet running.

## Token isolation

Two containers share one network namespace. The agent container gets model keys only. The tools container is
the only one given the Home Assistant token, and the agent reaches the tools on loopback
([compose.yml#L5-L19](https://github.com/petekaik/bounded-home-agents/blob/50ac059ee952a038addedf7f6ac6ab3ac3bf49e5/mona/compose.yml#L5-L19)). A prompt injection that takes over the agent still has no
token to leak and no API to call beyond the tools.

## What the tools allow

| Tool | Limit | Enforced at |
|---|---|---|
| Read state and history | Fullmatch allowlist of two GET paths, at most 10 entities | [house_tools.py#L16-L31](https://github.com/petekaik/bounded-home-agents/blob/50ac059ee952a038addedf7f6ac6ab3ac3bf49e5/mona/house_tools.py#L16-L31) |
| Adjust a setting | `input_number` or `input_boolean` only, labelled `mona_tunable`, within its own min and max | [house_tools.py#L53-L72](https://github.com/petekaik/bounded-home-agents/blob/50ac059ee952a038addedf7f6ac6ab3ac3bf49e5/mona/house_tools.py#L53-L72) |
| Control a device | `light` and `cover` only; anything labelled `mona_never` refused | [house_tools.py#L76-L86](https://github.com/petekaik/bounded-home-agents/blob/50ac059ee952a038addedf7f6ac6ab3ac3bf49e5/mona/house_tools.py#L76-L86) |
| Notify | One fixed push service, 500 characters | [house_tools.py#L102-L106](https://github.com/petekaik/bounded-home-agents/blob/50ac059ee952a038addedf7f6ac6ab3ac3bf49e5/mona/house_tools.py#L102-L106) |

**Never locks.** A lock is in the `lock` domain, which is not in the control map, so the call is refused before
any request is made ([house_tools.py#L78-L81](https://github.com/petekaik/bounded-home-agents/blob/50ac059ee952a038addedf7f6ac6ab3ac3bf49e5/mona/house_tools.py#L78-L81)). The `mona_never` label is a
second fence for lights or covers a person wants out of reach. The test asserts that lock and alarm calls are
refused and that no service was called ([test_house_tools.py#L27-L36](https://github.com/petekaik/bounded-home-agents/blob/50ac059ee952a038addedf7f6ac6ab3ac3bf49e5/mona/test_house_tools.py#L27-L36)).

The label lists are read from Home Assistant on every call, so a person changes Mona's reach in the Home
Assistant UI, and Mona cannot change it: labels are not a tool.

## Other tools

- **Latency prober** ([perf_tools.py#L29-L56](https://github.com/petekaik/bounded-home-agents/blob/50ac059ee952a038addedf7f6ac6ab3ac3bf49e5/mona/perf_tools.py#L29-L56)): a websocket ping every 5 seconds,
  kept 30 days. Used in the [event-loop case](case-event-loop-stalls.md).
- **Loop profiler** ([perf_tools.py#L140-L155](https://github.com/petekaik/bounded-home-agents/blob/50ac059ee952a038addedf7f6ac6ab3ac3bf49e5/mona/perf_tools.py#L140-L155)): turns asyncio debug on for at
  most 120 seconds and always back off, then names the jobs that blocked the loop.
- **Floor planner**: see the [floor-heating case](case-floor-heating.md).

## Review record

Mona's analyses go through review before anything changes. Two corrections so far: in the
[dusk-blinds case](case-dusk-blinds.md) she named the wrong integration, and in a door-light case her first
explanation missed that the light's own delayed state change looked like a person. Both were corrected and the
correction was written into her diagnosis skill. The skill text is not published.
