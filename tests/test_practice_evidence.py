import io
import json
import shutil
import socket
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

from athena.practice.audit_cli import main as audit_main
from athena.practice.evidence import (
    KNOWN_DRILLS,
    PNG_SIGNATURE,
    PracticeEvidence,
    PracticePack,
)
from athena.practice.evidence_role import EvidenceRole
from athena.practice.truth_listener import LoopbackTruthReceiver


ROOT = Path(__file__).resolve().parents[1]
PACK = ROOT / "packs" / "practice-range"
PNG_FIXTURE = (
    PNG_SIGNATURE
    + (13).to_bytes(4, "big")
    + b"IHDR"
    + (1).to_bytes(4, "big")
    + (1).to_bytes(4, "big")
    + b"fixture"
)


def _write_json(path, value):
    path.write_text(json.dumps(value, separators=(",", ":")) + "\n", encoding="utf-8")


def _truth(timestamp, screenshot=None):
    value = {
        "timestamp": timestamp,
        "game_state": "play",
        "player_position": [1, 2, 3],
        "facing_deg": 90,
        "shields": 75,
        "ammo": 24,
        "objects": [
            {
                "id": "enemy-1",
                "kind": "heavy",
                "distance_m": 12,
                "screen_box": [10, 20, 30, 40],
            }
        ],
    }
    if screenshot is not None:
        value["screenshot"] = screenshot
    return value


def _result(drill="look", *, seed=1337, completed=True):
    return {
        "drill": drill,
        "seed": seed,
        "completed": completed,
        "time": 12.5,
        "shots": 10,
        "hits": 8,
        "accuracy": 0.8,
        "friendly_hits": 0,
        "times_down": 0,
    }


class EvidenceFixture:
    def __init__(self, *, truth_hz=30, frame_hz=5):
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)
        _write_json(
            self.root / "run.json",
            {
                "format_version": 1,
                "created_utc": "2026-12-05T18:00:00Z",
                "seed": 1337,
                "drill": "look",
                "truth_hz": truth_hz,
                "frame_hz": frame_hz,
            },
        )
        shutil.copyfile(PACK / "hud.json", self.root / "hud_layout.json")
        self.write_truth(rate=30, frame_hz=frame_hz)
        self.write_results([_result()])

    def write_truth(self, *, rate, frame_hz=5):
        frame_names = set()
        lines = []
        for index in range(31):
            name = None
            if frame_hz and index and index % (30 // frame_hz) == 0:
                name = f"frame-{index:08d}.png"
                frame_names.add(name)
            lines.append(json.dumps(_truth(index / rate), separators=(",", ":")))
            if name is not None:
                lines[-1] = json.dumps(_truth(index / rate, name), separators=(",", ":"))
        (self.root / "truth.jsonl").write_text("\n".join(lines) + "\n", encoding="utf-8")
        frames = self.root / "frames"
        if frames.exists():
            shutil.rmtree(frames)
        if frame_hz:
            frames.mkdir()
            for name in frame_names:
                (frames / name).write_bytes(PNG_FIXTURE)

    def write_results(self, results):
        (self.root / "results.jsonl").write_text(
            "".join(json.dumps(value, separators=(",", ":")) + "\n" for value in results),
            encoding="utf-8",
        )

    def close(self):
        self.temporary.cleanup()


class PracticePackTests(unittest.TestCase):
    def test_pack_matches_the_private_answer_key_contract(self):
        pack = PracticePack.load(PACK)
        self.assertEqual(pack.drills, KNOWN_DRILLS)
        self.assertEqual(pack.truth_hz, 30)
        self.assertEqual((pack.minimum_samples, pack.required_agreement), (300, 0.97))
        self.assertEqual(len(pack.hud_layout.regions), 8)

    def test_pack_rejects_answer_key_access_for_the_agent(self):
        with self.assertRaises(PermissionError):
            PracticeEvidence.open(
                ROOT / "does-not-exist",
                role=EvidenceRole.AGENT,
                pack=PracticePack.load(PACK),
            )


class PracticeEvidenceTests(unittest.TestCase):
    def setUp(self):
        self.pack = PracticePack.load(PACK)
        self.fixture = EvidenceFixture()
        self.addCleanup(self.fixture.close)

    def open(self):
        return PracticeEvidence.open(
            self.fixture.root,
            role=EvidenceRole.GRADER,
            pack=self.pack,
        )

    def test_validates_30_hz_results_hud_and_labelled_frames(self):
        evidence = self.open()
        audit = evidence.audit()
        self.assertEqual(audit.truth_frames, 31)
        self.assertAlmostEqual(audit.observed_truth_hz, 30)
        self.assertEqual(audit.results, 1)
        self.assertEqual(audit.completed_drills, {"look"})
        self.assertEqual(audit.labelled_frames, 5)

    def test_can_require_completed_results_for_all_ten_drills(self):
        self.fixture.write_results([_result(drill) for drill in KNOWN_DRILLS])
        audit = self.open().audit(require_all_drills=True)
        self.assertEqual(audit.completed_drills, set(KNOWN_DRILLS))

    def test_rejects_a_truth_stream_that_is_not_30_hz(self):
        self.fixture.write_truth(rate=20)
        with self.assertRaisesRegex(ValueError, "cadence was"):
            self.open().audit()

    def test_rejects_missing_or_orphaned_frame_files(self):
        frames = self.fixture.root / "frames"
        next(frames.iterdir()).unlink()
        (frames / "orphan.png").write_bytes(PNG_FIXTURE)
        with self.assertRaisesRegex(ValueError, "labelled frames differ"):
            self.open()

    def test_rejects_inconsistent_result_accuracy(self):
        result = _result()
        result["accuracy"] = 0.9
        self.fixture.write_results([result])
        with self.assertRaisesRegex(ValueError, "hits divided by shots"):
            self.open()

    def test_rejects_blank_jsonl_records(self):
        path = self.fixture.root / "results.jsonl"
        path.write_text(path.read_text(encoding="utf-8") + "\n", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "blank record"):
            self.open()

    def test_audit_requires_a_drill_result(self):
        self.fixture.write_results([])
        with self.assertRaisesRegex(ValueError, "at least one drill result"):
            self.open().audit()

    def test_frame_capture_requires_a_truth_label(self):
        self.fixture.write_truth(rate=30, frame_hz=0)
        with self.assertRaisesRegex(ValueError, "no truth frame labels"):
            self.open()

    def test_rejects_a_runtime_hud_layout_that_differs_from_the_pack(self):
        layout = json.loads((PACK / "hud.json").read_text(encoding="utf-8"))
        layout["regions"]["ammo"] = [0.8, 0.03, 0.16, 0.10]
        _write_json(self.fixture.root / "hud_layout.json", layout)
        with self.assertRaisesRegex(ValueError, "differs from the practice pack"):
            self.open()

    def test_trainer_can_read_the_same_private_evidence(self):
        evidence = PracticeEvidence.open(
            self.fixture.root,
            role=EvidenceRole.TRAINER,
            pack=self.pack,
        )
        self.assertEqual(evidence.results[0].drill, "look")

    def test_operator_cli_reports_the_validated_run(self):
        output = io.StringIO()
        with redirect_stdout(output):
            exit_code = audit_main(
                [
                    str(self.fixture.root),
                    "--pack",
                    str(PACK),
                    "--role",
                    "grader",
                    "--json",
                ]
            )
        report = json.loads(output.getvalue())
        self.assertEqual(exit_code, 0)
        self.assertEqual(report["observed_truth_hz"], 30)
        self.assertEqual(report["completed_drills"], ["look"])


class LoopbackTruthTests(unittest.TestCase):
    def test_receives_one_truth_frame_over_loopback(self):
        with LoopbackTruthReceiver(0, role=EvidenceRole.GRADER) as receiver:
            sender = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            self.addCleanup(sender.close)
            packet = json.dumps(_truth(1.5), separators=(",", ":")).encode() + b"\n"
            sender.sendto(packet, ("127.0.0.1", receiver.port))
            frame = receiver.receive(timeout=1)
        self.assertEqual((frame.timestamp, frame.objects[0].kind), (1.5, "heavy"))

    def test_refuses_agent_and_non_loopback_receivers(self):
        with self.assertRaises(PermissionError):
            LoopbackTruthReceiver(0, role=EvidenceRole.AGENT)
        with self.assertRaisesRegex(ValueError, "only to loopback"):
            LoopbackTruthReceiver(0, role=EvidenceRole.GRADER, host="0.0.0.0")


if __name__ == "__main__":
    unittest.main()
