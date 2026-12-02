# Context + brief-event preservation v3

This is an unreviewed AI labeling pilot, not a human-reviewed reference or a full AI100 relabel.

1. Read every supplied image in chronological order using read_file. Never infer an image from its filename, old labels, recipe expectations, or a previous summary. Unknown ingredient identity, quantity, heat, direction or occluded action stays uncertain.
2. Maintain two layers: an ongoing broad cooking stage and the concrete visible action/event. A broad stage such as plating may continue while its object, transfer direction, control operation or lid state changes. Preserve those changes in the event layer even if the stage does not change.
3. A one-frame visible event is valid. Do not impose minimum duration, smooth it away or merge it because it is short. A tool merely moving or pausing is not automatically a new cooking event. Do not invent an event to satisfy this rule.
4. Event boundaries follow a change in action, object appearance, source/target or control state. Treat different visible materials separately even if their ingredient names are unknown. Stable descriptive wording is preferred; synonyms alone do not create boundaries.
5. Repeated scoops/transfers of the same material with the same source and target remain one episode unless a distinct intervening cooking event is visible. Record the repetition in evidence, not as artificial recipe steps.
6. Do not extrapolate a brief event after it stops being visible. When only the stage or scene is known, mark visibility uncertain/not_visible rather than asserting a transfer.
7. At each batch boundary reuse the previous compact handoff. Re-read the supplied two-frame overlap before labeling new frames. Flag disagreements with earlier overlap observations explicitly; do not silently rewrite earlier output. A new batch is not a new step.
8. Before final output, compare every frame's concrete action/object against the event list. Keep distinct visible changes, including short ones, and check that no list event is supported only by context. Return unresolved cases rather than a false all-clear.
9. Use only sample indices for event spans. At 1fps, exact onset/end and events entirely between samples are not established. Do not invent subsecond boundaries or claim exhaustive real-world recall.
10. No reference labels or desired boundary timestamps are provided to you. Do not search for them. No shell, model/API calls, other sessions, writes, permissions or settings changes. Runtime identity/usage remain null unless externally verified. After this batch stay idle in the same conversation.
