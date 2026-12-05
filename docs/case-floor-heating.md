# Case: floor heating on spot prices

**Goal.** An electric floor must be warm before the morning and evening showers and warm enough afterwards to
dry the floor structure, while buying electricity in the cheapest 15-minute slots of the day-ahead market.

**Model.** First order, one step per 15 minutes, fitted by least squares on 14 days of history
([floor_planner.py#L21-L52](https://github.com/petekaik/bounded-home-agents/blob/50ac059ee952a038addedf7f6ac6ab3ac3bf49e5/mona/floor_planner.py#L21-L52)):

`dT = a*u + b*(T_room - T_floor) + c*(T_out - T_floor) + d`

`a` is the heater's gain, `b` the pull of the room, `c` of the outdoors. A fit that comes out unphysical
(negative gain) falls back to safe defaults.

**Plan.** Simulate with no extra heating; at the first goal the floor would miss, add the earlier slot with the
lowest price per degree gained at that goal; repeat
([floor_planner.py#L64-L88](https://github.com/petekaik/bounded-home-agents/blob/50ac059ee952a038addedf7f6ac6ab3ac3bf49e5/mona/floor_planner.py#L64-L88)). Every goal carries a margin of twice the
model's RMSE. Goals apply only while the house is in use
([floor_planner.py#L91-L101](https://github.com/petekaik/bounded-home-agents/blob/50ac059ee952a038addedf7f6ac6ab3ac3bf49e5/mona/floor_planner.py#L91-L101)).

**The device.** A Heatit WiFi6 floor thermostat. No Home Assistant integration exists for it, so Home Assistant
reads and writes its undocumented local REST API directly: status every 30 seconds, one POST endpoint for every
parameter, with on/off and the setpoint taken from Heatit's own driver for another hub
([heatit_wifi6.yaml#L7-L54](https://github.com/petekaik/bounded-home-agents/blob/9f074bcccb3e3057f8e29c3b485ccb2e745f4248/heating/heatit_wifi6.yaml#L7-L54)). The setpoint becomes an ordinary number
entity ([heatit_wifi6.yaml#L71-L84](https://github.com/petekaik/bounded-home-agents/blob/9f074bcccb3e3057f8e29c3b485ccb2e745f4248/heating/heatit_wifi6.yaml#L71-L84)). Nothing goes through a cloud.

**Bounded.** The planner's only write is a plan sensor. A Home Assistant automation applies it, and falls back
to its own price rules when the plan is more than 40 minutes old, so a crashed planner costs money, not comfort
([apply_plan.yaml#L36-L38](https://github.com/petekaik/bounded-home-agents/blob/9f074bcccb3e3057f8e29c3b485ccb2e745f4248/heating/apply_plan.yaml#L36-L38)). The heating itself stays on; only the setpoint
moves between a comfort and an eco temperature, so the tiled floor never goes cold
([apply_plan.yaml#L44-L52](https://github.com/petekaik/bounded-home-agents/blob/9f074bcccb3e3057f8e29c3b485ccb2e745f4248/heating/apply_plan.yaml#L44-L52)).

**Check.** `python3 mona/floor_planner.py` recovers known coefficients from synthetic data and confirms the
plan buys only the cheap slots ([floor_planner.py#L105-L120](https://github.com/petekaik/bounded-home-agents/blob/50ac059ee952a038addedf7f6ac6ab3ac3bf49e5/mona/floor_planner.py#L105-L120)).

**Result.** Not published: the planner started on 2026-11-29, too few days for a fair cost comparison.
