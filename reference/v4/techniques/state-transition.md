# Technique: state transition

Use when the requirement is about a lifecycle: states, actions (approve, cancel, close, restore), order of steps.

1. Draw a state × action table → next state or "rejected", per the source. Write it to
   `/work/out/st-<requirement id>.md`. A cell the source does not cover is a BA question.
2. Valid transitions: perform, then read back the new state and check the side effects the source mentions.
3. Invalid transitions: out-of-order actions, repeated actions, actions on a finished object. They must be rejected and
   the state must not change.
4. Put the object in the right starting state with `kit scenario` (an action chain), never by editing data directly.

Common failure: testing only the main path. Try at least one forbidden transition for every state the source mentions.
