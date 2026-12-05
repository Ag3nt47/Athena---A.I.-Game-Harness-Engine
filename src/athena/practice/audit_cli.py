"""Operator CLI for auditing one Unity practice-range evidence directory."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from athena.practice.evidence import PracticeEvidence, PracticePack
from athena.practice.evidence_role import EvidenceRole


def parser() -> argparse.ArgumentParser:
    root = argparse.ArgumentParser(
        prog="python -m athena.practice.audit_cli",
        description="validate a private Unity practice-range evidence run",
    )
    root.add_argument("run_directory", type=Path)
    root.add_argument("--pack", type=Path, required=True)
    root.add_argument(
        "--role",
        choices=(EvidenceRole.GRADER.value, EvidenceRole.TRAINER.value),
        default=EvidenceRole.GRADER.value,
    )
    root.add_argument("--require-all-drills", action="store_true")
    root.add_argument("--json", action="store_true")
    return root


def main(argv: list[str] | None = None) -> int:
    arguments = parser().parse_args(argv)
    pack = PracticePack.load(arguments.pack)
    evidence = PracticeEvidence.open(
        arguments.run_directory,
        role=EvidenceRole(arguments.role),
        pack=pack,
    )
    audit = evidence.audit(require_all_drills=arguments.require_all_drills)
    result = {
        "run_directory": str(audit.run_directory),
        "truth_frames": audit.truth_frames,
        "duration_seconds": audit.duration_seconds,
        "observed_truth_hz": audit.observed_truth_hz,
        "results": audit.results,
        "completed_drills": sorted(audit.completed_drills),
        "labelled_frames": audit.labelled_frames,
    }
    if arguments.json:
        print(json.dumps(result, indent=2))
    else:
        print(
            "PASS  practice evidence: "
            f"{audit.truth_frames} truth frames at {audit.observed_truth_hz:.3f} Hz; "
            f"{audit.results} results; {audit.labelled_frames} labelled frames"
        )
        print("Completed drills: " + ", ".join(sorted(audit.completed_drills)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
