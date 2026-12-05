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
| Practice truth feed | `src/athena/practice/truth_listener.py` | Bounded JSON lines, geometry, and object counts plus a role-gated loopback-only UDP receiver; no real-game data source. |
| Practice evidence pipeline | `packs/practice-range`, `src/athena/practice/evidence.py` | Validates the 30 Hz run cadence, result arithmetic, exact runtime HUD layout, and one-to-one labelled PNG frames. The agent role is denied before evidence is read; the pack limits its observation policy to screen and sound. |
| Tactical calculations | `src/athena/hud/tactical/solution.py` | Range, lead, shots, time-to-kill, and threat estimates include source and confidence. |
| Takeover teaching | `src/athena/training/takeover.py` | Human activity wins immediately; lead-up actions are retained as correction context. |
| Video import planning | `src/athena/training/video_import.py` | Bounded encounter grouping and frame-budget selection; it does not decode or upload video. |
| Safe preflight CLI | `src/athena/preflight.py`, `src/athena/cli.py` | Read-only checks; input and runtime modes stay off and unimplemented. |
| Unity practice-range source | `practice-range/Assets/PracticeRange/Scripts` | Thirteen reconstructed scripts and repository contract tests cover all ten drills, seeded construction, staged states, primitive-shape semantics, HUD, truth/results/layout/frame outputs, loopback-only truth, and player/grader isolation. Unity import, compilation, human play, and built-player output inspection remain pending. |

## Not yet implemented or accepted

- The Unity practice-range scripts described by the plan were not included with the attached PDF. A source reconstruction now exists, but it has not yet been imported or compiled by Unity and is not runtime-accepted.
- Screen/audio capture, virtual controller output, focus-loss and global-stop enforcement require the Windows runtime.
- No Halo, MCC, Steam, or game-memory integration exists. The harness must remain screen-and-sound only and single-player only.
- The practice-range pack exists, but no Halo pack, detector weights, HUD renderer, Blackboard transport, MCP server, trainer application, installer, or standalone GUI exists yet.
- No application release exists. Version 0.1.0 is a Python foundation package, not a claim that gameplay milestones passed.

## Next acceptance sequence

1. Import and compile the reconstructed 13-script Unity project, then make all ten drills playable by a human.
2. Pass the answer-key stream, results, layout, and labelled-frame outputs from a built player through the evidence audit, including an all-ten-drills result check.
3. Run the 15-minute Windows hardware test before selecting detector or capture dependencies.
4. Implement capture, input, focus-loss, physical-controller takeover, and global stop as a separately audited Windows service.
5. Package a standalone app only after the practice-range and safety acceptance tests pass.
