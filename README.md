# Athena A.I. Harness Engine

**Foundation 0.1.0 · safe pure logic, no gameplay runtime yet**

*A standalone AI gameplay harness that learns from your demonstrations.*

Athena now contains the first tested, dependency-free Python foundation for game-state holds, verified controls, bounded conditional orders, evidence-gated lessons, practice grading and truth frames, tactical estimates, human takeover, and offline video timeline selection. It also includes a read-only preflight CLI. It does **not** capture a game, inject input, ship a Unity range, or claim a playable app yet. See [the implementation ledger](docs/IMPLEMENTATION_STATUS.md) for the exact boundary.

```bash
python3 -m unittest discover -s tests -v
PYTHONPATH=src python3 -m athena.cli preflight --json
```

The same foundation is also available [written in Blood](#blood-version), an experimental second version kept beside the Python one.

Athena is designed to turn a player's demonstrations, corrections, and commentary into a playbook an AI agent can use and improve. The first planned commercial-game target is the offline **Halo: Combat Evolved Anniversary** campaign in **Halo: The Master Chief Collection** on Steam, after validation in Athena’s own practice range.

The Windows PC will run the game, capture gameplay, and handle immediate controller decisions. A paired Mac can run the strategist, review recordings, and host the operator console. Athena is designed to run standalone, with Consilium available as an optional integration.

## Blood version

[`blood/`](blood/README.md) holds a second version of the 0.1.0 foundation written in [Blood](https://github.com/anomalyco/blood), a new compiled language: the same nine pure-logic modules and the same read-only `preflight` command. The Python package remains the reference.

```bash
cd blood
blood test
blood build athena.cli.main -o athena-preflight && ./athena-preflight preflight --json
```

- **Checked against Python.** All 48 Python tests are ported and pass, with 30 more added. Across 48,000 random inputs the two versions gave the same results, apart from 70 range and lead-angle values that differ in the sixteenth significant digit. The two `preflight` commands print identical output.
- **Faster.** Five million tactical calculations take about 0.15 seconds, against 12 to 14 seconds in Python. Athena has no runtime yet, so this is headroom for the planned real-time loop, not a fix for a current problem.
- **Experimental.** Blood is early pre-alpha with no compatibility promise, and its Windows support is experimental. The port is pinned to Blood 0.0.26 and has been built and tested on Linux only.

The [Blood README](blood/README.md) lists what was measured, what Blood adds, and where the two versions differ.

## Long-term vision

Athena aims to let local and online AI models learn unfamiliar games through observation, demonstrations, practice, and human correction. The goal is to carry skills from one game to another and keep those skills when switching models.

- **Replaceable AI models.** A shared observation and action interface will let adapters connect online or local models. Vision models can inspect frames, and text-only models can work from structured observations. Athena will keep time-sensitive input and stop controls local.
- **Learn an unfamiliar game.** Start with a small goal, identify or relearn controls, watch a demonstration, try the task, and ask for help when confidence is low. Use screen and sound as the baseline and save verified discoveries in the game’s playbook.
- **Carry skills across games.** Keep skills such as reading menus, following waypoints, and recognizing interaction prompts separate from a particular game’s controls and HUD. Verify transfer in a second environment before treating a skill as reusable.
- **Optional coordination.** Athena owns the observation, action, and learning interfaces. Consilium can coordinate the Windows PC and Mac, route work to models, and organize review sessions. Athena is also designed to work standalone with a local model.

### First transfer test

Teach Athena a task in the Unity practice range, then give it a second environment with a different layout and remapped controls. Compare how many demonstrations it needs against a fresh start. Repeat with a cloud model and a local model using the same interface. The range’s ground truth is for grading and training. The playing agent will use screen and sound.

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

## HUD and console themes

Athena will start in **Modern Cyber**. A theme picker in settings will let you switch the HUD and console among three styles and remember your choice.

| Theme | Look |
| --- | --- |
| **Modern Cyber** · default | Dark navy panels, thin blue and cyan outlines, and amber alerts, based on the blue visor draft. |
| **Retro ’84** | Squared panels, monospaced readouts, and warm arcade accents, based on Consilium’s Retro ’84 theme. |
| **Green Phosphor** | Bright green monospaced text and linework on near-black, with the look of a futuristic 1980s terminal. |

## Jump in when Athena gets stuck

If Athena stalls or needs help, the player can take over immediately and demonstrate the next move. Athena will release its held inputs, record what led up to the takeover and what the player did, and use that correction as a candidate lesson. Once control returns to Athena, a replay or a fresh attempt can check whether the lesson helps in the same situation.

## Step aside, recall a strategy, and continue

When Athena is unsure what to do, it can move to a safe in-game spot or pause if the game allows it. It can then look up relevant strategies, routes, or past player corrections from the slower data drive and bring the useful parts into RAM. Before continuing, Athena will check that the strategy still fits the current situation.

The lookup will run in the background. Immediate controls and frequently used skills will stay in RAM so Athena can respond while the drive is busy. If Athena cannot safely step aside or find a relevant lesson, it can use a known fallback or ask the player to take over.

## Local data storage

On Windows, the planned data location is `F:\Athena` when the F drive is available. The data folder will be configurable so Athena can use a different location on another machine. Recordings, replay clips, training data, and learned playbooks will live there outside the source checkout. If the configured drive is missing, Athena should prompt for another location before recording.

## First development milestones

1. Bring up the Unity practice range and run the starter tests. Benchmark the Windows PC with capture and detector load.
2. Verify focus-loss, stop-hotkey, and physical-controller takeover behavior, including clearing held inputs and rejecting stale commands.
3. Record and replay a short campaign segment, then validate assisted observations and demonstrated route following.
4. Add paired Mac planning, review, and local-model play before evaluating screen-only campaign runs.
5. Package the standalone harness, the optional HUD, and Consilium integration.

## Possible research additions

- **Training and evaluation inspired by Quake III Capture the Flag.** Explore self-play, varied opponents and starting conditions, and evaluation on unfamiliar scenarios using Athena’s own implementation and Unity practice range. Compare a baseline against runs with player takeovers to see whether human corrections improve later attempts. [Jaderberg et al., *Human-level performance in 3D multiplayer games with population-based reinforcement learning*](https://arxiv.org/abs/1807.01281)

## Intended scope

Athena is a general-purpose gameplay harness designed to learn across games. Development starts with the offline Halo MCC campaign using its official anti-cheat-disabled launch option. Online co-op and multiplayer are also design targets, with support to be validated per game and mode where automation is allowed. Controller output is opt-in and stops outside active gameplay, on focus loss, or when the player takes over. The assisted bridge reads player state only. Personal recordings and game assets stay outside the repository.

**Status:** Design draft and local prototyping plan. Builds and downloads are coming later.
