# Athena practice range

This Unity 6 project reconstructs the practice range specified by the Game Harness plan. The range is built entirely from primitive shapes at runtime; it has no dependency on a prepared scene, game files, memory inspection, network traffic, or debug hooks.

## Open and run

1. Open `practice-range/` as a Unity 6 3D project. Unity resolves the Input System and Unity UI packages from `Packages/manifest.json`.
2. Open a new empty scene and press Play. `PracticeRangeApp` installs itself automatically.
3. Press F1 through F10 for `look`, `move`, `static_targets`, `moving_targets`, `friend_or_foe`, `pickups`, `use_switch`, `survive`, `heavy`, and `mission`.
4. Press the same function key or Backspace to restart a drill from the same seed.

Keyboard/mouse controls are WASD, mouse look, left click, E, R, Q, Space, Shift, and P/Escape. The range also supports a connected gamepad through Unity's Input System and changes its prompt labels when gamepad input is detected.

For a built player, use:

```text
PracticeRange.exe -drill mission -auto -seed 1337 -frames 5 -randomize -output F:\Athena\practice-run
```

- `-drill <name>` selects one of the ten named drills.
- `-auto` starts the selected drill without a function key.
- `-seed <integer>` makes placement, motion phases, and optional color variation repeatable.
- `-frames [1..30]` writes labelled PNG frames at the requested rate (default 5 Hz when no rate follows).
- `-randomize` enables seed-derived color variation without changing the seed.
- `-output <directory>` chooses the evidence root; each run gets a unique timestamp-and-seed subdirectory. Without it, evidence goes under `Application.persistentDataPath`, outside the source checkout.
- `-truth-port <port>` changes the loopback UDP truth port; `0` disables UDP.

## Evidence boundary

The grader-only recorder writes:

- `truth.jsonl` at 30 Hz, with game state, player state, and visible objects' distances and screen boxes;
- `results.jsonl`, one summary per completed or timed-out drill;
- `hud_layout.json`, using normalized top-left coordinates;
- `frames/`, when explicitly requested, with each filename included in its truth line.

The same truth lines are sent only to IPv4 loopback by default. Nothing in `RangePlayer` or `RangeWeapon` exposes truth to the playing agent. The player-visible channel remains the rendered picture and sound.

After a built-player run finishes, audit its timestamped run directory from the
repository root:

```text
python -m athena.practice.audit_cli F:\Athena\practice-run\<run-id> --pack packs/practice-range --role grader --require-all-drills --json
```

Set `PYTHONPATH=src` when Athena is not installed. The audit checks the measured
30 Hz cadence, result arithmetic, the runtime HUD layout, and a one-to-one
mapping between truth labels and PNG files. The same API also permits the
trainer role and rejects the agent role before reading the run.

## Acceptance status

Repository tests verify the package inventory, drill order, seeded construction, input gating, shape semantics, state screens, evidence schema, loopback-only transport, truth isolation, pack/runtime HUD agreement, results, cadence, and labelled-frame integrity. Those tests do not substitute for Unity. The package remains runtime-unaccepted until Unity imports and compiles it, a human completes all ten drills, and a built player's four evidence outputs pass the Python audit.
