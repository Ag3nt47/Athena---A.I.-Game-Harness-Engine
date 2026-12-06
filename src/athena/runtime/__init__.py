"""Fail-closed runtime components for capture and local input safety."""

from .capture import CaptureError, CaptureSession, CapturedFrame, ScreenRegion, WindowsGdiCapture
from .game_state import RuntimeGameState
from .input import InputCommand, InputError, WindowsKeyboardInput
from .service import GameRuntime
from .safety import (
    HaltReason,
    RuntimeMode,
    RuntimeSnapshot,
    SafetyRuntime,
    SafetyRuntimeError,
    SafetyWatchdog,
)
from .windows import WindowsHotkeyProbe, WindowsTargetWindow, WindowsXInputProbe

__all__ = [
    "CaptureError",
    "CaptureSession",
    "CapturedFrame",
    "HaltReason",
    "GameRuntime",
    "InputCommand",
    "InputError",
    "RuntimeGameState",
    "RuntimeMode",
    "RuntimeSnapshot",
    "SafetyRuntime",
    "SafetyRuntimeError",
    "SafetyWatchdog",
    "ScreenRegion",
    "WindowsGdiCapture",
    "WindowsHotkeyProbe",
    "WindowsKeyboardInput",
    "WindowsTargetWindow",
    "WindowsXInputProbe",
]
