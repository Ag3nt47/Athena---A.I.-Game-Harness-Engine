"""Assemble capture, game-state gating, input safety, and the watchdog."""

from __future__ import annotations

import time
from collections.abc import Callable, Mapping

from athena.core.game_state import GamePhase, GameState, GameStateDetector

from .capture import (
    CaptureBackend,
    CaptureError,
    CaptureSession,
    CapturedFrame,
    ScreenRegion,
    WindowsGdiCapture,
)
from .game_state import RuntimeGameState
from .input import InputBackend, InputCommand, WindowsKeyboardInput
from .safety import RuntimeSnapshot, SafetyRuntime, SafetyRuntimeError, SafetyWatchdog
from .windows import WindowsHotkeyProbe, WindowsTargetWindow, WindowsXInputProbe


class GameRuntime:
    """Keep capture and input safety in one explicitly started lifetime."""

    def __init__(
        self,
        capture: CaptureBackend,
        output: InputBackend,
        *,
        region_probe: Callable[[], ScreenRegion],
        focus_probe: Callable[[], bool],
        stop_probe: Callable[[], bool],
        human_probe: Callable[[], bool],
        detector: GameStateDetector | None = None,
        clock: Callable[[], float] = time.monotonic,
        watchdog_seconds: float = 0.5,
        watchdog_poll_seconds: float = 0.025,
    ) -> None:
        if not callable(region_probe):
            raise TypeError("region_probe must be callable")
        self._clock = clock
        self._region_probe = region_probe
        self._focus_probe = focus_probe
        self._stop_probe = stop_probe
        self.capture = CaptureSession(capture, clock=clock)
        self.game_state = RuntimeGameState(detector)
        self.safety = SafetyRuntime(
            output,
            focus_probe=focus_probe,
            stop_probe=stop_probe,
            human_probe=human_probe,
            game_state_probe=lambda: self.game_state.state,
            clock=clock,
            watchdog_seconds=watchdog_seconds,
        )
        self.watchdog = SafetyWatchdog(
            self.safety,
            poll_seconds=watchdog_poll_seconds,
        )

    @classmethod
    def for_windows(
        cls,
        hwnd: int,
        *,
        expected_pid: int | None = None,
        controller_index: int = 0,
        stop_keys: tuple[int, ...] = (0x7B,),
        detector: GameStateDetector | None = None,
        watchdog_seconds: float = 0.5,
        watchdog_poll_seconds: float = 0.025,
    ) -> GameRuntime:
        """Bind the runtime to one authenticated process/window identity."""

        target = WindowsTargetWindow(hwnd, expected_pid=expected_pid)
        stop = WindowsHotkeyProbe(stop_keys)
        human = WindowsXInputProbe(controller_index)
        return cls(
            capture=WindowsGdiCapture(),
            output=WindowsKeyboardInput(),
            region_probe=target.capture_region,
            focus_probe=target.is_focused,
            stop_probe=stop.is_active,
            human_probe=human.is_active,
            detector=detector,
            watchdog_seconds=watchdog_seconds,
            watchdog_poll_seconds=watchdog_poll_seconds,
        )

    @property
    def snapshot(self) -> RuntimeSnapshot:
        return self.safety.snapshot

    @property
    def state(self) -> GameState:
        return self.game_state.state

    def start(self) -> None:
        """Start the watchdog while leaving input released."""

        self.watchdog.start()

    def observe(
        self,
        clues: Mapping[GamePhase | str, float],
    ) -> CapturedFrame:
        """Capture one frame, update game state, and enforce any revocation."""

        if not self.watchdog.running:
            raise SafetyRuntimeError("runtime watchdog must be running before capture")
        self.safety.poll()
        try:
            if self._stop_probe() is not False:
                raise CaptureError("capture stopped by the global stop control")
            if self._focus_probe() is not True:
                raise CaptureError("capture requires the target window to be focused")
            region = self._region_probe()
            frame = self.capture.capture(region)
        except Exception as exc:
            try:
                failed_at = self._clock()
            except Exception:
                failed_at = 0.0
            self.game_state.capture_failed(failed_at)
            self.safety.poll()
            if isinstance(exc, CaptureError):
                raise
            raise CaptureError("runtime capture failed closed") from exc
        try:
            self.game_state.update(frame, clues)
        except Exception as exc:
            self.game_state.capture_failed(frame.captured_at)
            self.safety.poll()
            raise CaptureError("game-state update failed closed") from exc
        self.safety.poll()
        return frame

    def arm(self) -> RuntimeSnapshot:
        if not self.watchdog.running:
            raise SafetyRuntimeError("runtime watchdog must be running before arming")
        return self.safety.arm()

    def submit(self, command: InputCommand) -> RuntimeSnapshot:
        if not self.watchdog.running:
            raise SafetyRuntimeError("runtime watchdog must be running before input")
        return self.safety.submit(command)

    def shutdown(self) -> RuntimeSnapshot:
        if self.watchdog.running:
            return self.watchdog.stop()
        return self.safety.shutdown()

    def __enter__(self) -> GameRuntime:
        self.start()
        return self

    def __exit__(self, *_exc: object) -> None:
        self.shutdown()
