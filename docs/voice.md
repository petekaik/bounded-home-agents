# Voice: which speech-to-text fits Finnish home commands

**Question.** Home Assistant's voice commands in Finnish failed often. Is the speech-to-text model the problem,
and does giving it the home's own device and room names as a prompt help?

**Setup.** 26 Finnish commands aimed at real device names, each spoken by two synthetic voices: 52 clips of 1.2 to
3.4 s. Seven speech-to-text configurations ran on a Mac M1 CPU. Each transcript went through Home Assistant's own
intent matcher in a dry run, so a clip counts as correct only if it would have switched exactly the meant device.
The run was repeated after a fix to Home Assistant's Finnish sentences and aliases.

**Results** ([stt-bench-2026-12.json](https://github.com/petekaik/bounded-home-agents/blob/9f074bcccb3e3057f8e29c3b485ccb2e745f4248/data/stt-bench-2026-12.json#L6-L14)):

| Configuration | Correct before fix | Correct after fix | Wrong device | Median latency |
|---|---|---|---|---|
| Whisper small | 7 / 52 | 19 / 52 | 0 | 1.5 s |
| **Whisper small + home names** | 17 / 52 | **44 / 52** | 0 | 2.7 s |
| Parakeet TDT v3 | 13 / 52 | 29 / 52 | 0 | 0.10 s |
| Whisper large-v3-turbo + home names | 20 / 52 | 46 / 52 | 0 | 39 s |

([small + names, L8](https://github.com/petekaik/bounded-home-agents/blob/9f074bcccb3e3057f8e29c3b485ccb2e745f4248/data/stt-bench-2026-12.json#L8), [Parakeet, L11](https://github.com/petekaik/bounded-home-agents/blob/9f074bcccb3e3057f8e29c3b485ccb2e745f4248/data/stt-bench-2026-12.json#L11),
[turbo + names, L13](https://github.com/petekaik/bounded-home-agents/blob/9f074bcccb3e3057f8e29c3b485ccb2e745f4248/data/stt-bench-2026-12.json#L13))

**What it showed.** The model was only half the problem. Giving the model the home's names more than doubled
small Whisper's correct commands (7 to 17), and the rest of the misses were Home Assistant's own sentence gaps and a
common verb misspelling, which the sentence fix closed (17 to 44). The large model is two correct commands better
and about 15 times slower, so the small model with names is the choice. It is not running yet: today the phone's own speech-to-text
feeds the pipeline. No configuration ever switched the wrong
device: a miss ends as "no match", so the house does nothing rather than the wrong thing.

**Decision.** AI agents ran the bench and wrote the sentence fix; Petteri chose the small model with names on the
numbers, and approved deploying the fix.

**Not measured.** Real voices in the real rooms: all clips are synthetic, and one of the two voices is much harder
for every model. The number of real commands that now succeed has not been counted.
