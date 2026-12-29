# Athena implementation status

This ledger maps the Game Harness build plan to code that is actually present. It deliberately separates tested pure logic from runtime claims that still require Windows hardware, Unity, capture, or controller input.

## Implemented in 0.1.0

| Plan area | Source | Verification |
| --- | --- | --- |
| Hold-time game-state detection | `src/athena/core/game_state.py` | Fails closed under ambiguity and revokes input permission while non-play evidence accumulates. |
| Device-family discovery and verified bindings | `src/athena/core/controls.py` | Required actions remain unavailable until individually verified. |
| Conditional orders | `src/athena/interface/orders.py` | Strict schema, six-second maximum lifetime, pack vocabulary checks, and veto-first resolution. |
| Fast/slow lessons | `src/athena/memory/lessons.py` | Promotion uses the plan's minimum successes and success-rate thresholds; genre transfer needs two proven games. |
| Practice grading | `src/athena/practice/grading.py` | Supports numeric tolerances, detection overlap, and the proposed 97% of 300 graduation rule. |
| Practice truth feed | `src/athena/practice/truth_listener.py` | Bounded JSON lines and object counts; no real-game data source. |
| Tactical calculations | `src/athena/hud/tactical/solution.py` | Range, lead, shots, time-to-kill, and threat estimates include source and confidence. |
| Takeover teaching | `src/athena/training/takeover.py` | Human activity wins immediately; lead-up actions are retained as correction context. |
| Video import planning | `src/athena/training/video_import.py` | Bounded encounter grouping and frame-budget selection; it does not decode or upload video. |
| Safe preflight CLI | `src/athena/preflight.py`, `src/athena/cli.py` | Read-only checks; input and runtime modes stay off and unimplemented. |

## Blood port of 0.1.0

Every row above also exists in Blood under [`blood/`](../blood/README.md): the nine pure-logic modules in the `athena` package and the preflight command in `athena.cli`. The Python package remains the reference.

| Evidence | Result |
| --- | --- |
| Ported tests | All 48 Python tests pass in Blood, with 30 added; 78 in total. |
| Differential run (`blood/compare/compare.py`) | 48,000 random inputs through both versions: identical results, apart from 70 range and lead-angle values that differ by at most two units in the last place. |
| Preflight output | Identical text, JSON and exit codes across ten argument sets. |
| Platforms | Linux x86-64 only. Windows and macOS are not built or tested. |
| Compiler | Blood 0.0.26, pre-alpha, pinned in `blood/workspace.blood`. |

The port makes no runtime claim that the Python foundation does not make.

## Not yet implemented or accepted

- The Unity practice-range scripts described by the plan were not included with the attached PDF and do not exist in the repository.
- Screen/audio capture, virtual controller output, focus-loss and global-stop enforcement require the Windows runtime.
- No Halo, MCC, Steam, or game-memory integration exists. The harness must remain screen-and-sound only and single-player only.
- No detector weights, game packs, HUD renderer, Blackboard transport, MCP server, trainer, installer, or standalone GUI exists yet.
- No application release exists. Version 0.1.0 is a Python foundation package, not a claim that gameplay milestones passed.

## Next acceptance sequence

1. Recreate or recover the 13 Unity practice-range scripts, open them in the installed Unity version, and make all ten drills playable.
2. Produce the answer-key stream, results, layout, and labelled-frame outputs used by the tested grading code.
3. Run the 15-minute Windows hardware test before selecting detector or capture dependencies.
4. Implement capture, input, focus-loss, physical-controller takeover, and global stop as a separately audited Windows service.
5. Package a standalone app only after the practice-range and safety acceptance tests pass.
