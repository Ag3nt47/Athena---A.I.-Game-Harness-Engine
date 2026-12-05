# Athena upgrade audit - 2026-12-05

## Verified baseline

- Main revision: `82c6372fe0774dd069bcab4da21d984ca383a83c`.
- Windows Python 3.12.10: 48 unittest tests passed.
- Import confirmed from this audit worktree.
- CLI version: `Athena 0.1.0`.
- Unity staging revision `6aca23d` separately passed 58 tests.
  That result belongs to the practice-range feature branch.

## Source and launcher

`pyproject.toml` maps the `athena` console script to `athena.cli:main`.
The source entry point is `python -m athena.cli`.
CLI `--version` reads `src/athena/__init__.py`.

Main provides foundation code and the preflight command.
`docs/IMPLEMENTATION_STATUS.md` tracks the remaining runtime components.

The bounded Windows search found the Unity staging checkout and no Athena
shortcut or launch script in the checked Desktop, Start Menu and
D:/Agent47 locations. This does not establish absence elsewhere.

## Concrete changes and verification

1. Consolidate the duplicate version definitions in `pyproject.toml`
   and `src/athena/__init__.py`.
   Verify installed package metadata, `athena.__version__` and CLI
   `--version` agree in an isolated installation.

2. Add Ruff defect checks and a secrets scan to
   `.github/workflows/ci.yml`, with repository configuration.
   Verify both checks run alongside the existing OS/Python test matrix.

3. Implement task #45's Windows safety runtime under `src/athena`.
   Keep `docs/IMPLEMENTATION_STATUS.md` aligned with implementation.
   Verify capture, focus loss, stop controls and physical takeover
   on Windows with recorded evidence.

4. Define Windows runtime dependencies and packaging after runtime
   implementation establishes the requirements.
   Verify installation and CLI behavior in a clean Windows environment.

## Limits

Passing Python tests does not establish Unity compilation, player
behavior or Windows input safety. Unity-dependent work remains on hold
following the human's decision to defer sign-in.
