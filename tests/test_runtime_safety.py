import time
import unittest

from athena.core.game_state import GamePhase, GameState
from athena.runtime.capture import CaptureError, ScreenRegion
from athena.runtime.input import InputCommand
from athena.runtime.safety import (
    HaltReason,
    RuntimeMode,
    SafetyRuntime,
    SafetyRuntimeError,
    SafetyWatchdog,
)
from athena.runtime.service import GameRuntime


class FakeOutput:
    def __init__(self):
        self.held = frozenset()
        self.releases = 0
        self.fail_set = False
        self.fail_release = False

    def set_held(self, keys):
        if self.fail_set:
            raise OSError("injection failed")
        self.held = frozenset(keys)

    def release_all(self):
        self.releases += 1
        if self.fail_release:
            raise OSError("release failed")
        self.held = frozenset()


class FakeCapture:
    def __init__(self):
        self.fail = False

    def capture_bgra(self, region):
        if self.fail:
            raise OSError("capture failed")
        return b"\x00" * (region.width * region.height * 4)


class Harness:
    def __init__(self, *, watchdog_seconds=0.5, real_clock=False):
        self.output = FakeOutput()
        self.focused = True
        self.stopped = False
        self.human = False
        self.state = GameState(GamePhase.PLAY, 0.99, 0.0)
        self.now = 1.0
        clock = time.monotonic if real_clock else lambda: self.now
        self.runtime = SafetyRuntime(
            self.output,
            focus_probe=lambda: self.focused,
            stop_probe=lambda: self.stopped,
            human_probe=lambda: self.human,
            game_state_probe=lambda: self.state,
            clock=clock,
            watchdog_seconds=watchdog_seconds,
        )

    def command(self, sequence=1, *, held=frozenset({0x41}), lifetime=0.2):
        return InputCommand(sequence, self.now, self.now + lifetime, held)


class RuntimeSafetyTests(unittest.TestCase):
    def test_input_is_disarmed_by_default_and_explicitly_armed(self):
        harness = Harness()
        with self.assertRaisesRegex(SafetyRuntimeError, "not armed"):
            harness.runtime.submit(harness.command())
        self.assertEqual(harness.runtime.arm().mode, RuntimeMode.ARMED)
        snapshot = harness.runtime.submit(harness.command())
        self.assertEqual(snapshot.held_keys, frozenset({0x41}))

    def test_focus_loss_releases_and_never_resumes_implicitly(self):
        harness = Harness()
        harness.runtime.arm()
        harness.runtime.submit(harness.command())
        harness.focused = False

        snapshot = harness.runtime.poll()

        self.assertEqual((snapshot.mode, snapshot.reason), (RuntimeMode.RELEASED, HaltReason.FOCUS_LOST))
        self.assertEqual(harness.output.held, frozenset())
        harness.focused = True
        self.assertEqual(harness.runtime.poll().mode, RuntimeMode.RELEASED)
        harness.runtime.arm()
        self.assertEqual(harness.runtime.snapshot.mode, RuntimeMode.ARMED)

    def test_global_stop_releases_and_cannot_arm_while_held(self):
        harness = Harness()
        harness.runtime.arm()
        harness.runtime.submit(harness.command())
        harness.stopped = True
        snapshot = harness.runtime.poll()
        self.assertEqual((snapshot.mode, snapshot.reason), (RuntimeMode.STOPPED, HaltReason.GLOBAL_STOP))
        with self.assertRaisesRegex(SafetyRuntimeError, "global_stop"):
            harness.runtime.arm()
        harness.stopped = False
        self.assertEqual(harness.runtime.arm().mode, RuntimeMode.ARMED)

    def test_physical_takeover_releases_and_requires_rearm(self):
        harness = Harness()
        harness.runtime.arm()
        harness.runtime.submit(harness.command())
        harness.human = True
        snapshot = harness.runtime.poll()
        self.assertEqual(snapshot.reason, HaltReason.HUMAN_TAKEOVER)
        self.assertEqual(harness.output.held, frozenset())
        harness.human = False
        self.assertEqual(harness.runtime.poll().mode, RuntimeMode.RELEASED)

    def test_non_play_game_state_releases(self):
        harness = Harness()
        harness.runtime.arm()
        harness.runtime.submit(harness.command())
        harness.state = GameState(GamePhase.MENU, 0.9, harness.now)
        self.assertEqual(harness.runtime.poll().reason, HaltReason.GAME_STATE)

    def test_expired_repeated_and_future_commands_fail_closed(self):
        cases = (
            lambda harness: InputCommand(2, 0.0, 0.5, frozenset({0x41})),
            lambda harness: InputCommand(1, harness.now, harness.now + 0.2, frozenset({0x41})),
            lambda harness: InputCommand(2, harness.now + 1, harness.now + 2, frozenset({0x41})),
            lambda harness: InputCommand(2, 0.0, harness.now + 0.2, frozenset({0x41})),
            lambda harness: InputCommand(2, harness.now, harness.now + 2, frozenset({0x41})),
        )
        for make_command in cases:
            with self.subTest(case=make_command):
                harness = Harness()
                harness.runtime.arm()
                if make_command is cases[1]:
                    harness.runtime.submit(harness.command())
                with self.assertRaisesRegex(SafetyRuntimeError, "stale"):
                    harness.runtime.submit(make_command(harness))
                self.assertEqual(harness.runtime.snapshot.reason, HaltReason.STALE_COMMAND)
                self.assertEqual(harness.output.held, frozenset())

    def test_watchdog_releases_held_input(self):
        harness = Harness(watchdog_seconds=0.25)
        harness.runtime.arm()
        harness.runtime.submit(harness.command(lifetime=1.0))
        harness.now += 0.24
        self.assertEqual(harness.runtime.poll().held_keys, frozenset({0x41}))
        harness.now += 0.26
        snapshot = harness.runtime.poll()
        self.assertEqual(snapshot.reason, HaltReason.WATCHDOG)
        self.assertEqual(harness.output.held, frozenset())

    def test_command_deadline_releases_before_watchdog(self):
        harness = Harness(watchdog_seconds=1.0)
        harness.runtime.arm()
        harness.runtime.submit(harness.command(lifetime=0.1))
        harness.now += 0.1
        snapshot = harness.runtime.poll()
        self.assertEqual(snapshot.reason, HaltReason.STALE_COMMAND)
        self.assertEqual(harness.output.held, frozenset())

    def test_sensor_and_output_failures_fail_closed(self):
        harness = Harness()
        harness.runtime.arm()
        harness.runtime._focus_probe = lambda: (_ for _ in ()).throw(OSError("probe"))
        self.assertEqual(harness.runtime.poll().reason, HaltReason.SENSOR_FAILURE)

        harness = Harness()
        harness.runtime.arm()
        harness.output.fail_set = True
        with self.assertRaisesRegex(SafetyRuntimeError, "failed closed"):
            harness.runtime.submit(harness.command())
        self.assertEqual(harness.runtime.snapshot.reason, HaltReason.OUTPUT_FAILURE)

    def test_clock_exception_releases_input_without_killing_watchdog(self):
        broken = [False]

        def clock():
            if broken[0]:
                raise OSError("clock unavailable")
            return time.monotonic()

        output = FakeOutput()
        runtime = SafetyRuntime(
            output,
            focus_probe=lambda: True,
            stop_probe=lambda: False,
            human_probe=lambda: False,
            game_state_probe=lambda: GameState(GamePhase.PLAY, 0.99, 0.0),
            clock=clock,
            watchdog_seconds=1.0,
        )
        runtime.arm()
        now = clock()
        runtime.submit(InputCommand(1, now, now + 0.5, frozenset({0x41})))
        watchdog = SafetyWatchdog(runtime, poll_seconds=0.005)
        watchdog.start()
        broken[0] = True

        deadline = time.monotonic() + 0.5
        while runtime.snapshot.reason is not HaltReason.SENSOR_FAILURE:
            if time.monotonic() >= deadline:
                self.fail("watchdog did not fail closed after a clock exception")
            time.sleep(0.005)

        self.assertTrue(watchdog.running)
        self.assertEqual(output.held, frozenset())
        broken[0] = False
        self.assertEqual(watchdog.stop().mode, RuntimeMode.CLOSED)

    def test_arm_refuses_unverified_release(self):
        harness = Harness()
        harness.output.fail_release = True
        with self.assertRaisesRegex(SafetyRuntimeError, "release failed"):
            harness.runtime.arm()
        self.assertEqual(harness.runtime.snapshot.reason, HaltReason.OUTPUT_FAILURE)
        self.assertIsNotNone(harness.runtime.snapshot.release_error)

    def test_failed_release_is_retained_and_retried(self):
        harness = Harness()
        harness.runtime.arm()
        harness.runtime.submit(harness.command())
        harness.output.fail_release = True
        harness.focused = False
        snapshot = harness.runtime.poll()
        self.assertEqual(snapshot.held_keys, frozenset({0x41}))
        self.assertIsNotNone(snapshot.release_error)

        harness.output.fail_release = False
        snapshot = harness.runtime.poll()
        self.assertEqual(snapshot.held_keys, frozenset())
        self.assertIsNone(snapshot.release_error)

    def test_failed_shutdown_keeps_watchdog_available_for_release_retry(self):
        harness = Harness(watchdog_seconds=1.0, real_clock=True)
        harness.runtime.arm()
        now = time.monotonic()
        harness.runtime.submit(InputCommand(1, now, now + 1, frozenset({0x41})))
        watchdog = SafetyWatchdog(harness.runtime, poll_seconds=0.005)
        watchdog.start()
        harness.output.fail_release = True

        with self.assertRaisesRegex(SafetyRuntimeError, "watchdog remains active"):
            watchdog.stop()
        self.assertTrue(watchdog.running)
        self.assertNotEqual(harness.runtime.snapshot.mode, RuntimeMode.CLOSED)
        self.assertEqual(harness.runtime.snapshot.held_keys, frozenset({0x41}))

        harness.output.fail_release = False
        deadline = time.monotonic() + 0.5
        while harness.runtime.snapshot.release_error is not None:
            if time.monotonic() >= deadline:
                self.fail("watchdog did not retry the failed shutdown release")
            time.sleep(0.005)
        self.assertEqual(watchdog.stop().mode, RuntimeMode.CLOSED)
        self.assertEqual(harness.output.held, frozenset())

    def test_watchdog_thread_releases_without_caller_polling(self):
        harness = Harness(watchdog_seconds=0.02, real_clock=True)
        harness.runtime.arm()
        now = time.monotonic()
        harness.runtime.submit(InputCommand(1, now, now + 1, frozenset({0x41})))
        watchdog = SafetyWatchdog(harness.runtime, poll_seconds=0.005)
        watchdog.start()
        deadline = time.monotonic() + 0.5
        while harness.runtime.snapshot.reason is not HaltReason.WATCHDOG:
            if time.monotonic() >= deadline:
                self.fail("watchdog did not release held input")
            time.sleep(0.005)
        self.assertEqual(harness.output.held, frozenset())
        self.assertEqual(watchdog.stop().mode, RuntimeMode.CLOSED)
        with self.assertRaisesRegex(RuntimeError, "closed"):
            watchdog.start()

    def test_game_runtime_requires_watchdog_and_fails_closed_on_capture_loss(self):
        now = [1.0]
        output = FakeOutput()
        capture = FakeCapture()
        runtime = GameRuntime(
            capture,
            output,
            region_probe=lambda: ScreenRegion(0, 0, 1, 1),
            focus_probe=lambda: True,
            stop_probe=lambda: False,
            human_probe=lambda: False,
            clock=lambda: now[0],
            watchdog_seconds=1.0,
            watchdog_poll_seconds=0.1,
        )
        with self.assertRaisesRegex(SafetyRuntimeError, "watchdog"):
            runtime.arm()
        runtime.start()
        runtime.observe({"play": 0.9})
        now[0] += 0.21
        runtime.observe({"play": 0.9})
        runtime.arm()
        runtime.submit(InputCommand(1, now[0], now[0] + 0.5, frozenset({0x41})))
        capture.fail = True

        try:
            with self.assertRaisesRegex(CaptureError, "capture"):
                runtime.observe({"play": 0.9})

            self.assertEqual(runtime.snapshot.reason, HaltReason.GAME_STATE)
            self.assertEqual(output.held, frozenset())
        finally:
            runtime.shutdown()

    def test_game_runtime_fails_closed_when_state_update_raises(self):
        class BrokenDetector:
            state = GameState(GamePhase.PLAY, 0.99, 0.0)

            def update(self, _now, clues):
                if clues:
                    raise ValueError("invalid detector evidence")
                self.state = GameState(GamePhase.UNCERTAIN, 0.0, 0.0)
                return self.state

        now = [1.0]
        output = FakeOutput()
        runtime = GameRuntime(
            FakeCapture(),
            output,
            region_probe=lambda: ScreenRegion(0, 0, 1, 1),
            focus_probe=lambda: True,
            stop_probe=lambda: False,
            human_probe=lambda: False,
            detector=BrokenDetector(),
            clock=lambda: now[0],
            watchdog_seconds=1.0,
            watchdog_poll_seconds=0.1,
        )
        runtime.start()
        runtime.arm()
        runtime.submit(InputCommand(1, now[0], now[0] + 0.5, frozenset({0x41})))

        try:
            with self.assertRaisesRegex(CaptureError, "game-state update"):
                runtime.observe({"play": 0.9})
            self.assertEqual(runtime.snapshot.reason, HaltReason.GAME_STATE)
            self.assertEqual(output.held, frozenset())
        finally:
            runtime.shutdown()


if __name__ == "__main__":
    unittest.main()
