# Case: only one blind closed at dusk

**Symptom.** At sunset two blinds in one room should close. One did, one did not.

**Flow.** The owner asked for this order: Mona analyses and proposes, Claude reviews the proposal, Mona
implements, Claude reviews the change and validates it on the live system.

**Mona's analysis.** The dusk automation skips the second blind while the patio door next to it is open, so
nobody is shut out. The door sensor had been `unavailable` for days, and the automation's condition treated
anything other than "closed" as "maybe open", so the blind was skipped every evening without a word. Her
proposal: skip the blind only when the door is known to be open; when the state is unknown, close the blind and
send a push saying the sensor is not reporting.

**Review.** The logic was sound. One claim was wrong: Mona said the door sensor came from a Matter pairing. It
comes from the lock vendor's cloud integration. The fix did not depend on it, but a wrong cause in the record
sends the next person to the wrong place, so it was corrected before she implemented.

**Validation.** On the live system the template was evaluated in both states: with the sensor unavailable the
blind is included and the push is armed; with the door open the blind is excluded and no push fires.

**What it shows.** The agent found the cause from the logbook and history on its own. The review caught a
confident wrong detail. The fail-safe direction (close and tell a person) was chosen over the silent one.

Not published: the automation source and the logbook, which name rooms and devices.
