"""Windows focus, global-stop, and physical-controller probes."""

from __future__ import annotations

import ctypes
import sys
from dataclasses import dataclass

from .capture import ScreenRegion


def _windows_dll(name: str):
    if sys.platform != "win32":
        raise OSError("Windows runtime probes are available only on Windows")
    return ctypes.WinDLL(name, use_last_error=True)


class _Point(ctypes.Structure):
    _fields_ = [("x", ctypes.c_int32), ("y", ctypes.c_int32)]


class _Rect(ctypes.Structure):
    _fields_ = [
        ("left", ctypes.c_int32),
        ("top", ctypes.c_int32),
        ("right", ctypes.c_int32),
        ("bottom", ctypes.c_int32),
    ]


class WindowsTargetWindow:
    """Bind focus and capture geometry to one existing top-level window."""

    def __init__(self, hwnd: int, *, expected_pid: int | None = None) -> None:
        if type(hwnd) is not int or hwnd <= 0:
            raise ValueError("a positive target window handle is required")
        if expected_pid is not None and (type(expected_pid) is not int or expected_pid <= 0):
            raise ValueError("expected_pid must be a positive integer")
        self.hwnd = hwnd
        self.expected_pid = expected_pid
        self._user32 = _windows_dll("user32")
        self._configure_calls()
        if not self.is_alive():
            raise ValueError("target window does not exist")
        if expected_pid is not None and self.process_id() != expected_pid:
            raise ValueError("target window belongs to a different process")

    def _configure_calls(self) -> None:
        self._user32.IsWindow.argtypes = [ctypes.c_void_p]
        self._user32.IsWindow.restype = ctypes.c_int
        self._user32.GetForegroundWindow.argtypes = []
        self._user32.GetForegroundWindow.restype = ctypes.c_void_p
        self._user32.GetWindowThreadProcessId.argtypes = [
            ctypes.c_void_p,
            ctypes.POINTER(ctypes.c_uint32),
        ]
        self._user32.GetWindowThreadProcessId.restype = ctypes.c_uint32
        self._user32.GetClientRect.argtypes = [ctypes.c_void_p, ctypes.POINTER(_Rect)]
        self._user32.GetClientRect.restype = ctypes.c_int
        self._user32.ClientToScreen.argtypes = [ctypes.c_void_p, ctypes.POINTER(_Point)]
        self._user32.ClientToScreen.restype = ctypes.c_int

    def is_alive(self) -> bool:
        if not self._user32.IsWindow(self.hwnd):
            return False
        if self.expected_pid is None:
            return True
        try:
            return self.process_id() == self.expected_pid
        except OSError:
            return False

    def is_focused(self) -> bool:
        return self.is_alive() and self._user32.GetForegroundWindow() == self.hwnd

    def process_id(self) -> int:
        process_id = ctypes.c_uint32()
        if not self._user32.GetWindowThreadProcessId(self.hwnd, ctypes.byref(process_id)):
            raise OSError("GetWindowThreadProcessId failed")
        return int(process_id.value)

    def capture_region(self) -> ScreenRegion:
        if not self.is_alive():
            raise OSError("target window no longer exists")
        rectangle = _Rect()
        origin = _Point()
        if not self._user32.GetClientRect(self.hwnd, ctypes.byref(rectangle)):
            raise OSError("GetClientRect failed")
        if not self._user32.ClientToScreen(self.hwnd, ctypes.byref(origin)):
            raise OSError("ClientToScreen failed")
        width = rectangle.right - rectangle.left
        height = rectangle.bottom - rectangle.top
        return ScreenRegion(origin.x, origin.y, width, height)


class WindowsHotkeyProbe:
    """Poll a global chord; F12 is the default emergency stop."""

    def __init__(self, keys: tuple[int, ...] = (0x7B,)) -> None:
        if not keys or len(keys) > 4:
            raise ValueError("stop chord must contain one through four keys")
        if any(type(key) is not int or not 1 <= key <= 254 for key in keys):
            raise ValueError("stop chord must contain virtual-key integers")
        if len(set(keys)) != len(keys):
            raise ValueError("stop chord keys must be unique")
        self.keys = keys
        self._user32 = _windows_dll("user32")
        self._user32.GetAsyncKeyState.argtypes = [ctypes.c_int]
        self._user32.GetAsyncKeyState.restype = ctypes.c_short

    def is_active(self) -> bool:
        return all(self._user32.GetAsyncKeyState(key) & 0x8000 for key in self.keys)


class _XInputGamepad(ctypes.Structure):
    _fields_ = [
        ("wButtons", ctypes.c_uint16),
        ("bLeftTrigger", ctypes.c_uint8),
        ("bRightTrigger", ctypes.c_uint8),
        ("sThumbLX", ctypes.c_int16),
        ("sThumbLY", ctypes.c_int16),
        ("sThumbRX", ctypes.c_int16),
        ("sThumbRY", ctypes.c_int16),
    ]


class _XInputState(ctypes.Structure):
    _fields_ = [("dwPacketNumber", ctypes.c_uint32), ("Gamepad", _XInputGamepad)]


@dataclass(frozen=True, slots=True)
class _ControllerValues:
    buttons: int
    left_trigger: int
    right_trigger: int
    left_x: int
    left_y: int
    right_x: int
    right_y: int


class WindowsXInputProbe:
    """Report meaningful physical controller activity through XInput."""

    _NOT_CONNECTED = 1167

    def __init__(
        self,
        controller_index: int = 0,
        *,
        stick_deadzone: int = 8000,
        trigger_threshold: int = 30,
    ) -> None:
        if type(controller_index) is not int or not 0 <= controller_index <= 3:
            raise ValueError("controller index must be from 0 through 3")
        if not 0 <= stick_deadzone <= 32767:
            raise ValueError("stick deadzone is out of range")
        if not 0 <= trigger_threshold <= 255:
            raise ValueError("trigger threshold is out of range")
        self.controller_index = controller_index
        self.stick_deadzone = stick_deadzone
        self.trigger_threshold = trigger_threshold
        self._xinput = self._load_xinput()
        self._xinput.XInputGetState.argtypes = [ctypes.c_uint32, ctypes.POINTER(_XInputState)]
        self._xinput.XInputGetState.restype = ctypes.c_uint32

    @staticmethod
    def _load_xinput():
        last_error = None
        for name in ("xinput1_4", "xinput1_3", "xinput9_1_0"):
            try:
                return _windows_dll(name)
            except OSError as exc:
                last_error = exc
        raise OSError("no supported XInput library is available") from last_error

    def is_active(self) -> bool:
        state = _XInputState()
        result = self._xinput.XInputGetState(self.controller_index, ctypes.byref(state))
        if result == self._NOT_CONNECTED:
            return False
        if result != 0:
            raise OSError(f"XInputGetState failed with code {result}")
        values = _ControllerValues(
            state.Gamepad.wButtons,
            state.Gamepad.bLeftTrigger,
            state.Gamepad.bRightTrigger,
            state.Gamepad.sThumbLX,
            state.Gamepad.sThumbLY,
            state.Gamepad.sThumbRX,
            state.Gamepad.sThumbRY,
        )
        return bool(
            values.buttons
            or values.left_trigger > self.trigger_threshold
            or values.right_trigger > self.trigger_threshold
            or any(
                abs(value) > self.stick_deadzone
                for value in (
                    values.left_x,
                    values.left_y,
                    values.right_x,
                    values.right_y,
                )
            )
        )
