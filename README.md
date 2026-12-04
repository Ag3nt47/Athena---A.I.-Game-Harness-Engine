# Athena A.I. Harness Engine

**Coming soon · Project preview**

*A standalone AI gameplay harness that learns from your demonstrations.*

Athena is designed to turn a player's demonstrations, corrections, and commentary into a playbook an AI agent can use and improve. The first target is the offline **Halo: Combat Evolved Anniversary** campaign in **Halo: The Master Chief Collection** on Steam.

The Windows PC will run the game, capture gameplay, and handle immediate controller decisions. A paired Mac can run the strategist, review recordings, and host the operator console. Athena is designed to run standalone, with Consilium available as an optional integration.

## Planned features

| Area | What Athena is designed to do |
| --- | --- |
| Assisted play | Combine screen and sound with read-only observations of the player's own in-game state, such as position, facing, shields, and ammo. Detect enemies, allies, and pickups visually. |
| Screen-only play | Estimate state from video and audio, recognize places from demonstrated routes, and report confidence. Use comparisons against assisted-mode readings to validate each estimator before relying on it. |
| Real-time perception and controls | Capture screen and sound, read the HUD and objective text, recognize game states, discover and calibrate controller bindings, and map abstract actions to game inputs. |
| Local reflexes and navigation | Follow demonstrated routes, handle immediate movement and aiming, and apply deterministic survival rules. Keep local control responsive when the strategist is offline or an order expires. |
| Guided teaching and takeover | Synchronize gameplay video, sound, inputs, and spoken commentary. Let the player take over immediately, preserve the context around a correction, and request targeted demonstrations when confidence is low. |
| Learning from recordings | Import videos, generate timelines and encounter summaries, suggest training labels, and turn observations into candidate tactics for the player to review. |
| Strategy and agent tools | Support local or cloud agents through a high-level MCP interface. Use event-driven planning, structured conditional orders, and an observe/act/reset interface for research and learned policies. |
| Playbooks and memory | Keep fast rules for the local runtime and detailed lessons for planning. Promote lessons after review and repeat runs, and transfer them between games after validation. |
| Replay bench and review | Replay saved clips to measure perception, game-state, and tactical changes. Review run statistics and compare outcomes before approving playbook or behavior changes. |
| Optional tactical HUD | Display measured range, confidence, timing, threats, route guidance, and run status in a separate overlay and operator console. Include visor and debug views, theme support, and an overlay calibration test card. |
| Game packs and genre kits | Package HUD regions, controls, routes, detector references, game-state cues, and playbooks by game. Start with Halo CE, then expand to other MCC campaigns, a second shooter, and other genres. |
| Optional Consilium add-on | Provide approval-gated installation, paired Windows and Mac coordination, session health and stop controls, and a Game Mode screen. |
| Later research | Explore inferred controller actions from video, human-approved behavior modules, and fine-tuned movement policies evaluated against the replay bench. |

## First development milestones

1. Benchmark game performance on the Windows PC with capture and detector load.
2. Verify focus-loss, stop-hotkey, and physical-controller takeover behavior, including clearing held inputs and rejecting stale commands.
3. Record and replay a short campaign segment, then validate assisted observations and demonstrated route following.
4. Add paired Mac planning, review, and local-model play before evaluating screen-only campaign runs.
5. Package the standalone harness, the optional HUD, and Consilium integration.

## Intended scope

Offline single-player campaign only. For MCC, the plan uses its official anti-cheat-disabled launch option. Controller output is opt-in and stops outside active gameplay, on focus loss, or when the player takes over. The assisted bridge reads player state only. Personal recordings and game assets stay outside the repository.

**Status:** Design draft and local prototyping plan. Builds and downloads are coming later.
