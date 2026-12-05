# Practice-range game pack

This pack is the checked contract between Athena's Unity practice player and
its Python grader. The player writes the runtime `hud_layout.json` and evidence
files; the grader rejects a run when those files drift from this pack.

The `observation_policy` is a hard architectural boundary: the playing agent
receives only screen and sound. `truth.jsonl`, loopback truth UDP,
`results.jsonl`, `hud_layout.json`, and labelled frames belong to the grader and
trainer processes only. They must not be placed in an agent prompt, tool result,
or observation object.

Numeric and detector tolerances remain deliberately unconfigured. They need
calibration and human approval before Athena can claim that a reading has
graduated to a real game.
