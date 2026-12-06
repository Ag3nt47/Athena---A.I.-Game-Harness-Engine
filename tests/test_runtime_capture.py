import ctypes
import sys
import unittest

from athena.core.game_state import GamePhase
from athena.runtime.capture import (
    CaptureError,
    CaptureSession,
    CapturedFrame,
    ScreenRegion,
    WindowsGdiCapture,
)
from athena.runtime.game_state import RuntimeGameState
from athena.runtime.input import InputCommand, WindowsKeyboardInput, _Input
from athena.runtime.windows import WindowsHotkeyProbe, WindowsXInputProbe


class FakeCapture:
    def __init__(self, pixels: bytes):
        self.pixels = pixels
        self.regions = []

    def capture_bgra(self, region):
        self.regions.append(region)
        return self.pixels


class RuntimeCaptureTests(unittest.TestCase):
    def test_capture_session_sequences_bounded_bgra_frames(self):
        region = ScreenRegion(10, 20, 2, 1)
        backend = FakeCapture(b"\x00\x01\x02\xff" * 2)
        moments = iter((1.0, 1.1))
        session = CaptureSession(backend, clock=lambda: next(moments))

        first = session.capture(region)
        second = session.capture(region)

        self.assertEqual((first.sequence, second.sequence), (1, 2))
        self.assertEqual((first.captured_at, second.captured_at), (1.0, 1.1))
        self.assertEqual(backend.regions, [region, region])

    def test_capture_rejects_short_or_mutable_payloads(self):
        region = ScreenRegion(0, 0, 1, 1)
        with self.assertRaisesRegex(CaptureError, "byte count"):
            CaptureSession(FakeCapture(b"x"), clock=lambda: 1.0).capture(region)
        with self.assertRaisesRegex(CaptureError, "mutable"):
            CaptureSession(FakeCapture(bytearray(4)), clock=lambda: 1.0).capture(region)

    def test_capture_rejects_clock_regression(self):
        region = ScreenRegion(0, 0, 1, 1)
        moments = iter((2.0, 1.0))
        session = CaptureSession(FakeCapture(b"\x00" * 4), clock=lambda: next(moments))
        session.capture(region)
        with self.assertRaisesRegex(CaptureError, "backwards"):
            session.capture(region)

    def test_capture_rejects_nonfinite_clock(self):
        region = ScreenRegion(0, 0, 1, 1)
        session = CaptureSession(FakeCapture(b"\x00" * 4), clock=lambda: float("nan"))
        with self.assertRaisesRegex(CaptureError, "non-finite"):
            session.capture(region)

    def test_runtime_game_state_requires_ordered_frames_and_play_hold(self):
        runtime = RuntimeGameState()
        region = ScreenRegion(0, 0, 1, 1)
        first = CapturedFrame(1, 1.0, region, b"\x00" * 4)
        second = CapturedFrame(2, 1.21, region, b"\x00" * 4)

        self.assertFalse(runtime.update(first, {"play": 0.9}).input_allowed)
        self.assertTrue(runtime.update(second, {"play": 0.9}).input_allowed)
        self.assertEqual(runtime.update(second, {"play": 0.9}).phase, GamePhase.UNCERTAIN)

    def test_capture_failure_revokes_play_state(self):
        runtime = RuntimeGameState()
        region = ScreenRegion(0, 0, 1, 1)
        runtime.update(CapturedFrame(1, 1.0, region, b"\x00" * 4), {"play": 0.9})
        runtime.update(CapturedFrame(2, 1.3, region, b"\x00" * 4), {"play": 0.9})
        self.assertTrue(runtime.state.input_allowed)
        self.assertEqual(runtime.capture_failed(float("nan")).phase, GamePhase.UNCERTAIN)

    def test_command_validation_is_bounded(self):
        command = InputCommand(1, 1.0, 1.1, frozenset({0x41, 0x20}))
        self.assertEqual(command.held_keys, frozenset({0x41, 0x20}))
        with self.assertRaises(ValueError):
            InputCommand(1, 1.0, 1.1, frozenset(range(1, 18)))

    def test_native_input_structure_has_windows_abi_size(self):
        expected = 40 if ctypes.sizeof(ctypes.c_void_p) == 8 else 28
        self.assertEqual(ctypes.sizeof(_Input), expected)

    @unittest.skipIf(sys.platform == "win32", "non-Windows import guard")
    def test_windows_input_backend_cannot_start_on_other_platforms(self):
        with self.assertRaises(OSError):
            WindowsKeyboardInput()

    @unittest.skipUnless(sys.platform == "win32", "Windows backend smoke test")
    def test_windows_backends_load_without_sending_input(self):
        WindowsGdiCapture()
        output = WindowsKeyboardInput()
        WindowsHotkeyProbe()
        controller = WindowsXInputProbe()

        output.release_all()
        self.assertIs(type(controller.is_active()), bool)


if __name__ == "__main__":
    unittest.main()
