import json
import tempfile
import unittest
from pathlib import Path

from athena.runtime.input import InputCommand
from athena.runtime.safety import HaltReason, RuntimeMode, RuntimeSnapshot
from athena.runtime.windows_acceptance import (
    SCENARIO_ORDER,
    EvidenceRecorder,
    require_snapshot,
    run_scenarios,
    snapshot_record,
    wait_for,
)


class FakeClock:
    def __init__(self):
        self.now = 10.0

    def __call__(self):
        return self.now

    def sleep(self, seconds):
        self.now += seconds


class WindowsAcceptanceOrchestrationTests(unittest.TestCase):
    def test_fixed_scenario_order_is_recorded_and_persisted(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "evidence.json"
            clock = FakeClock()
            recorder = EvidenceRecorder(output, revision="a" * 40, clock=clock)
            called = []
            scenarios = {
                name: (lambda current=name: called.append(current))
                for name in SCENARIO_ORDER
            }

            run_scenarios(recorder, scenarios)
            recorder.finish(True)

            self.assertEqual(called, list(SCENARIO_ORDER))
            document = json.loads(output.read_text(encoding="utf-8"))
            self.assertTrue(document["success"])
            self.assertEqual(document["scenario_order"], list(SCENARIO_ORDER))
            self.assertEqual(
                [
                    event["scenario"]
                    for event in document["events"]
                    if event["event"] == "passed"
                ],
                list(SCENARIO_ORDER),
            )

    def test_first_failure_is_persisted_and_stops_later_scenarios(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "evidence.json"
            recorder = EvidenceRecorder(output, revision="b" * 40)
            called = []

            def scenario(name):
                def run():
                    called.append(name)
                    if name == "global_stop":
                        raise RuntimeError("F12 proof failed")

                return run

            scenarios = {name: scenario(name) for name in SCENARIO_ORDER}
            with self.assertRaisesRegex(RuntimeError, "F12 proof failed"):
                run_scenarios(recorder, scenarios)
            recorder.finish(False)

            self.assertEqual(called, list(SCENARIO_ORDER[:3]))
            document = json.loads(output.read_text(encoding="utf-8"))
            failed = [event for event in document["events"] if event["event"] == "failed"]
            self.assertEqual(len(failed), 1)
            self.assertEqual(failed[0]["scenario"], "global_stop")

    def test_wait_for_uses_a_bounded_deadline(self):
        clock = FakeClock()
        detection = wait_for(
            "third probe",
            lambda: clock.now >= 10.2,
            timeout=0.5,
            poll_seconds=0.1,
            clock=clock,
            sleep=clock.sleep,
        )
        self.assertAlmostEqual(detection, 10.2)
        with self.assertRaisesRegex(RuntimeError, "timed out"):
            wait_for(
                "impossible proof",
                lambda: False,
                timeout=0.2,
                poll_seconds=0.1,
                clock=clock,
                sleep=clock.sleep,
            )

    def test_snapshot_evidence_and_transition_validation(self):
        snapshot = RuntimeSnapshot(
            RuntimeMode.RELEASED,
            HaltReason.FOCUS_LOST,
            3,
            frozenset(),
        )
        require_snapshot(
            snapshot,
            mode=RuntimeMode.RELEASED,
            reason=HaltReason.FOCUS_LOST,
        )
        self.assertEqual(
            snapshot_record(snapshot),
            {
                "mode": "released",
                "reason": "focus_lost",
                "last_sequence": 3,
                "held_keys": [],
                "release_error": None,
            },
        )
        held = RuntimeSnapshot(
            RuntimeMode.RELEASED,
            HaltReason.FOCUS_LOST,
            3,
            frozenset({0x41}),
        )
        with self.assertRaisesRegex(RuntimeError, "retained held keys"):
            require_snapshot(
                held,
                mode=RuntimeMode.RELEASED,
                reason=HaltReason.FOCUS_LOST,
            )

    def test_live_command_limit_stays_below_one_second(self):
        command = InputCommand(1, 1.0, 1.9, frozenset({0x41}))
        self.assertLess(command.expires_at - command.issued_at, 1.0)


if __name__ == "__main__":
    unittest.main()
