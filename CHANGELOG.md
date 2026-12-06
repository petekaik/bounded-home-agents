# Changelog

## Unreleased

- Mona: LLM services, voice pipeline, and a "who does what" table between Home Assistant and Mona.
- Voice case: Finnish speech-to-text measured against Home Assistant's own matcher (data/stt-bench-2026-12.json).
- Floor heating case: the Heatit WiFi6 thermostat over its local REST API, and the automation that applies the plan.
- CI runs the checks listed in the README; this changelog.

## 2026-11-30

- Initial content: the panel loop (gates, canary, rollback ledger) and Mona, the operator agent with bounded tools;
  cases on dusk blinds, event-loop stalls and floor heating. (#1)
