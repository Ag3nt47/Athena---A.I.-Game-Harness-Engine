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
| Safe preflight CLI | `src/athena/preflight.py`, `src/athena/cli.py` | Read-only checks; input remains off and no runtime is started. |
| Windows safety building blocks | `src/athena/runtime` | Bounded GDI capture, target-window focus, F12 stop, XInput takeover, ordered game state, stale-command rejection, keyboard release, and a dedicated watchdog thread are covered by platform-neutral tests. Windows hardware acceptance is still pending. |

## Not yet implemented or accepted

- The Unity practice-range scripts described by the plan were not included with the attached PDF and do not exist in the repository.
- Audio capture and virtual-controller output are not implemented. Windows GDI capture and keyboard-output safety components exist, but focus-loss, global-stop, physical-controller takeover, and release behavior still require recorded Windows hardware acceptance before runtime use.
- No Halo, MCC, Steam, or game-memory integration exists. The harness must remain screen-and-sound only and single-player only.
- No detector weights, game packs, HUD renderer, Blackboard transport, MCP server, trainer, installer, or standalone GUI exists yet.
- No application release exists. Version 0.1.0 is a Python foundation package, not a claim that gameplay milestones passed.

## Next acceptance sequence

1. Recreate or recover the 13 Unity practice-range scripts, open them in the installed Unity version, and make all ten drills playable.
2. Produce the answer-key stream, results, layout, and labelled-frame outputs used by the tested grading code.
3. Run the 15-minute Windows hardware test before selecting detector or capture dependencies.
4. Exercise the safety runtime against a disposable Windows target and record focus-loss, F12 stop, physical-controller takeover, watchdog, held-key release, and stale-command evidence.
5. Package a standalone app only after the practice-range and safety acceptance tests pass.
