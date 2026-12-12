# Adjust Both Rooms with Siri

Use this personal iPhone Shortcut to set separate Kitchen and Bedroom heat
setpoints on Newark. It calls `script.adjust_both_rooms` on the selected Home
Assistant Companion server and speaks the script's result. The Shortcut needs
the Newark Companion account and Companion's **Perform action** on iOS 17 or
later. Nest executes through Google Device Access. [Companion Apple App
Intents](https://companion.home-assistant.io/docs/integrations/siri-shortcuts/)
· [Newark Nest integration](nest-integration.md)

## Build the Shortcut

1. In Shortcuts, create **Adjust Both Rooms**.
2. Add **Ask for Input** with type **Number**. Set the prompt to “Kitchen
   setpoint in degrees Fahrenheit?” Save its result as **Kitchen °F**.
3. Add a second **Ask for Input** with type **Number**. Set the prompt to
   “Bedroom setpoint in degrees Fahrenheit?” Save its result as **Bedroom °F**.
   Keep both prompts before the Home Assistant action. End the Shortcut if
   either result is missing. [Apple Ask for Input guide](https://support.apple.com/guide/shortcuts/use-the-ask-for-input-action-apd68b5c9161/ios)
4. Add a **Text** action with JSON in the shape below. Replace the two sample
   numbers with their respective Magic Variables and leave them outside
   quotation marks. [Apple variables guide](https://support.apple.com/guide/shortcuts/use-variables-apdd02c2780c/ios)

   ```json
   {"kitchen_f": 71, "bedroom_f": 69}
   ```

5. Add Home Assistant **Perform action**. Set **Server** to 300 Newark.
   Choose **`script.adjust_both_rooms`** and supply the Text action's output
   as **Action data**. Calling the script directly returns the result after
   its readback. [Home Assistant script responses](https://www.home-assistant.io/docs/automation/action/#response-data-from-scripts)
6. Use **Get Dictionary from Input** on the action result and **Get Dictionary
   Value** for the `message` key. Pass that value to **Speak Text**. If the
   action returns no message, say “Newark returned no verified result.”
7. Run it by saying “Hey Siri, Adjust Both Rooms.” Allow the Shortcut to use
   the existing Home Assistant account when prompted.

## Readback and verification

The script validates both whole Fahrenheit inputs against the two thermostats'
reported bounds. Both rooms must be available in Heat with Eco off and have
usable Fahrenheit setpoints. A failed preflight rejects the pair before
dispatch. The script sends each changed setpoint once, skips a matching
setpoint, and checks both targets through Home Assistant. It waits up to five
seconds after dispatch for the reported setpoints to match.

A verified result speaks both targets. A partial result identifies the
confirmed room and the room whose setpoint is unconfirmed. A failed result
means neither setpoint was confirmed. The returned `kitchen` and `bedroom`
objects contain each requested and observed Fahrenheit value where available.
Changes preserve the operating modes and the existing Nest schedules.

For an approved Newark validation, capture both original setpoints,
heat/preset status and schedule switches. Run with distinct targets, then
repeat with a different pair. Cancel at each prompt and confirm no dispatch.
Check a missing field, an invalid value, a matching target, and a rejected
non-Heat, Eco, or unavailable state. Use isolated fixtures for dispatch
errors and readback mismatches. Verify both final values and restore the
original targets using the approved procedure. Record iOS and Companion
versions, locked-phone behavior, Siri's spoken result, and time from Siri
invocation through both observed targets. Record whether the full dialogue
and verification met the ten-second goal.
