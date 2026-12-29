# Athena in Blood

A second version of the Athena 0.1.0 foundation, written in [Blood](https://github.com/anomalyco/blood). It covers the same ground as the Python package in [`src/athena`](../src/athena): all nine pure-logic modules and the read-only `preflight` command.

The Python package remains the reference. This version sits beside it and is checked against it; nothing in the Python package depends on it.

> **Blood is early pre-alpha.** Its developers promise no backward compatibility before 1.0, describe known gaps in the ownership checker, and call Windows support experimental. This port is pinned to Blood 0.0.26 and has been built and tested on Linux x86-64 only. Treat it as an experiment, not as the version to ship.

## Try it

Install Blood 0.0.26 from its [releases](https://github.com/anomalyco/blood/releases) (it needs Clang 16 or newer), then:

```sh
cd blood
blood test                                        # 78 tests
blood check && blood lint
blood build athena.cli.main -o athena-preflight
./athena-preflight preflight --json

blood build compare.main -o athena-compare        # Python against Blood
python3 compare/compare.py ./athena-compare
```

## What is here

| Folder | Package | Contents |
| --- | --- | --- |
| [`athena/`](athena) | `athena` | The nine pure-logic modules. Declares no capabilities. |
| [`cli/`](cli) | `athena.cli` | The preflight checks and the `athena` command. May use the file system, the environment and the terminal. |
| [`compare/`](compare) | `compare` | A tool that runs the same random cases through both versions and reports any difference. |

| Python | Blood |
| --- | --- |
| `athena/core/game_state.py` | [`athena/core/game_state.blood`](athena/core/game_state.blood) |
| `athena/core/controls.py` | [`athena/core/controls.blood`](athena/core/controls.blood) |
| `athena/interface/orders.py` | [`athena/interface/orders.blood`](athena/interface/orders.blood) |
| `athena/memory/lessons.py` | [`athena/memory/lessons.blood`](athena/memory/lessons.blood) |
| `athena/practice/grading.py` | [`athena/practice/grading.blood`](athena/practice/grading.blood) |
| `athena/practice/truth_listener.py` | [`athena/practice/truth_listener.blood`](athena/practice/truth_listener.blood) |
| `athena/hud/tactical/solution.py` | [`athena/hud/tactical/solution.blood`](athena/hud/tactical/solution.blood) |
| `athena/training/takeover.py` | [`athena/training/takeover.blood`](athena/training/takeover.blood) |
| `athena/training/video_import.py` | [`athena/training/video_import.blood`](athena/training/video_import.blood) |
| `athena/preflight.py` | [`cli/preflight.blood`](cli/preflight.blood) |
| `athena/cli.py` | [`cli/main.blood`](cli/main.blood) |

Tests sit beside each module in a `*_tests.blood` file.

## How it was checked

Measured on Linux x86-64 with Blood 0.0.26 and Python 3.13, on 29 December 2026.

- **Tests.** All 48 Python tests have a Blood counterpart with the same name and the same expectations. Another 30 tests cover behaviour the Python suite leaves untested, two of them with generated inputs. All 78 pass; `blood check` and `blood lint` report nothing.
- **Same answers as Python.** [`compare/compare.py`](compare/compare.py) runs 48,000 random inputs through both versions and compares the 51,000 results bit for bit. The game-state detector (20,000 steps), threat score, shots to kill, overlap score, frame selection and encounter grouping agreed on every result. Range and lead angle agreed on every accept-or-reject decision; 70 of their 10,000 values differed by at most two units in the last place (about one part in 10<sup>16</sup>), because Blood has its own `tan` and `atan2`.
- **Same command output.** `preflight` was run both ways with ten different argument sets, as text and as JSON, including missing, relative and non-ASCII folders. Output and exit code were identical each time.
- **Speed.** Five million threat-score and lead-angle calculations took about 0.15 seconds in Blood and 12 to 14 seconds in Python. One `preflight --json` run took about 2 milliseconds against 60. The built command is a single 247 KB file.

The speed figures are for arithmetic in a tight loop, where Python is at its slowest. Athena has no runtime yet, so they show headroom for the planned real-time loop, not a bottleneck that exists today.

## What Blood adds

- **Host access is visible.** The `athena` package declares `caps: []`, so it cannot give itself the file system, the network, the clock or a process: the compiler refuses a function that tries. A function could use one only by naming it in its signature, and no function in the package does. The `athena.cli` package is limited to files, the environment and the terminal.
- **Preflight is testable without a machine.** The checks ask for a file system and a disk through their signatures. Tests hand them an in-memory file system and a disk with a fixed amount of free space, so the free-space threshold is tested exactly.
- **Fewer representable mistakes.** Phases, drivers, operators and decision sources are closed sets, so a misspelt name does not compile. An action has exactly three parts, so an order cannot carry a fourth.
- **Checked numbers.** Integer overflow stops the program instead of wrapping, and a count such as `ammo` or `shots` cannot be negative.

## Where it differs from the Python version

The behaviour is the same wherever the Python tests pin it down. These differences are deliberate or forced by the language:

| Topic | Python | Blood |
| --- | --- | --- |
| Rejected input | Raises `ValueError` | Fails with `athena.Invalid`, carrying the same message |
| Unknown action in `verify` | Raises `KeyError` | Fails with `UnboundAction` |
| Keyword-only arguments | `threat_score(type_weight=..., ...)` | The same spelling, `threat_score(type_weight: ..., ...)`, filling a small query struct |
| Default arguments | `GameStateDetector()`, `TakeoverController()` | `GameStateDetector.standard()`, `TakeoverController.standard()` |
| `Box` | `Box(x, y, w, h)` | `ScreenBox.new(x, y, w, h)`; `Box` is Blood's built-in pointer type |
| Validated records (`Estimate`, `Box`, `TimelineEvent`) | Checked in `__post_init__` | Built only through `new`; fields are read through methods |
| Orders, lesson fast rules, truth frames | Python dictionaries | Parsed JSON (`std.json.Value`) |
| Actions | Dictionary with up to three keys | `Action` struct; each part is unset, cleared (`null`) or a named word |
| Rule state | Dictionary of any values | Map of numbers and words |
| Clues | Dictionary of phase to score | List of `Clue { phase, score }` |
| Takeover actions | Dictionary | Any type the caller chooses (`TakeoverController<A>`) |
| Booleans as numbers | `true` is accepted where a number is expected | Refused |
| Oversized whole numbers | `ammo` may be any size | Must fit in 64 bits |
| Not-a-number literals | `NaN` and `Infinity` parse, then fail the finite check | Not valid JSON; refused at parsing |
| Letters and spacing | Python's Unicode tables | Blood's Unicode tables, with simple case mapping; whitespace splitting in device prompts is ASCII |
| Command-line help and usage errors | Written by `argparse` | Hand-written; wording differs, exit codes match |
| Free disk space | `shutil.disk_usage` | One C function, [`cli/native/free_space.c`](cli/native/free_space.c), because Blood's standard library has no equivalent yet |

## Not done

- **Windows and macOS are untested.** The code has a Windows path (fully qualified paths, `GetDiskFreeSpaceExW`, the `D:\` data root) and should build on macOS, but neither has been compiled or run.
- **Linux only in CI.** The repository's workflow runs the Blood tests, check, lint and both comparisons on Linux. The job was added with this port and had not yet run on GitHub when this was written. The comparison covers the detector, the tactical estimates, the overlap score and the video selection; orders, lessons, controls, the truth feed and takeover are covered by their tests alone, so when one of those Python modules changes, change its Blood twin by hand.
- **No packaging.** Nothing is published or installed; you build it from this folder.
