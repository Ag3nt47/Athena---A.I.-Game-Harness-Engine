"""Bounded input commands and a Windows keyboard output backend."""

from __future__ import annotations

import ctypes
import sys
import threading
from collections.abc import Collection
from dataclasses import dataclass
from math import isfinite
from typing import Protocol


MAX_HELD_KEYS = 16


class InputError(RuntimeError):
    """An input command or operating-system injection failed."""


def _keys(values: Collection[int]) -> frozenset[int]:
    if isinstance(values, (str, bytes)):
        raise TypeError("held keys must be a collection of virtual-key integers")
    result = frozenset(values)
    if len(result) > MAX_HELD_KEYS:
        raise ValueError("at most 16 keys may be held")
    if any(type(value) is not int or not 1 <= value <= 254 for value in result):
        raise ValueError("virtual-key values must be integers from 1 through 254")
    return result


@dataclass(frozen=True, slots=True)
class InputCommand:
    sequence: int
    issued_at: float
    expires_at: float
    held_keys: frozenset[int]

    def __post_init__(self) -> None:
        if type(self.sequence) is not int or self.sequence < 1:
            raise ValueError("input sequence must be a positive integer")
        if type(self.issued_at) not in (int, float) or type(self.expires_at) not in (
            int,
            float,
        ):
            raise TypeError("input command times must be numeric")
        if not isfinite(self.issued_at) or not isfinite(self.expires_at):
            raise ValueError("input command times must be finite")
        if self.expires_at <= self.issued_at:
            raise ValueError("input command must expire after it is issued")
        object.__setattr__(self, "held_keys", _keys(self.held_keys))


class InputBackend(Protocol):
    def set_held(self, keys: Collection[int]) -> None: ...

    def release_all(self) -> None: ...


class _KeyboardInput(ctypes.Structure):
    _fields_ = [
        ("wVk", ctypes.c_uint16),
        ("wScan", ctypes.c_uint16),
        ("dwFlags", ctypes.c_uint32),
        ("time", ctypes.c_uint32),
        ("dwExtraInfo", ctypes.c_void_p),
    ]


class _MouseInput(ctypes.Structure):
    _fields_ = [
        ("dx", ctypes.c_int32),
        ("dy", ctypes.c_int32),
        ("mouseData", ctypes.c_uint32),
        ("dwFlags", ctypes.c_uint32),
        ("time", ctypes.c_uint32),
        ("dwExtraInfo", ctypes.c_void_p),
    ]


class _HardwareInput(ctypes.Structure):
    _fields_ = [
        ("uMsg", ctypes.c_uint32),
        ("wParamL", ctypes.c_uint16),
        ("wParamH", ctypes.c_uint16),
    ]


class _InputUnion(ctypes.Union):
    _fields_ = [
        ("mi", _MouseInput),
        ("ki", _KeyboardInput),
        ("hi", _HardwareInput),
    ]


class _Input(ctypes.Structure):
    _anonymous_ = ("data",)
    _fields_ = [("type", ctypes.c_uint32), ("data", _InputUnion)]


class WindowsKeyboardInput:
    """Track and inject a small virtual-key hold set through SendInput."""

    _INPUT_KEYBOARD = 1
    _KEYEVENTF_KEYUP = 0x0002

    def __init__(self) -> None:
        if sys.platform != "win32":
            raise OSError("Windows input output is available only on Windows")
        self._user32 = ctypes.WinDLL("user32", use_last_error=True)
        self._user32.SendInput.argtypes = [
            ctypes.c_uint,
            ctypes.POINTER(_Input),
            ctypes.c_int,
        ]
        self._user32.SendInput.restype = ctypes.c_uint
        self._lock = threading.RLock()
        self._held: frozenset[int] = frozenset()

    @property
    def held_keys(self) -> frozenset[int]:
        with self._lock:
            return self._held

    def set_held(self, keys: Collection[int]) -> None:
        desired = _keys(keys)
        with self._lock:
            releases = sorted(self._held - desired)
            presses = sorted(desired - self._held)
            try:
                self._send(releases, key_up=True)
                self._held -= frozenset(releases)
                self._send(presses, key_up=False)
                self._held |= frozenset(presses)
            except Exception:
                self._held = self._best_effort_release(self._held | desired)
                raise

    def release_all(self) -> None:
        with self._lock:
            held = self._held
            try:
                self._send(sorted(held), key_up=True)
            except Exception:
                self._held = self._best_effort_release(held)
                raise
            else:
                self._held = frozenset()

    def _best_effort_release(self, keys: Collection[int]) -> frozenset[int]:
        remaining = set(keys)
        for key in sorted(keys):
            try:
                self._send([key], key_up=True)
            except InputError:
                continue
            remaining.discard(key)
        return frozenset(remaining)

    def _send(self, keys: list[int], *, key_up: bool) -> None:
        if not keys:
            return
        events = (_Input * len(keys))()
        flags = self._KEYEVENTF_KEYUP if key_up else 0
        for index, key in enumerate(keys):
            events[index].type = self._INPUT_KEYBOARD
            events[index].ki = _KeyboardInput(key, 0, flags, 0, None)
        sent = self._user32.SendInput(len(events), events, ctypes.sizeof(_Input))
        if sent != len(events):
            raise InputError(f"SendInput accepted {sent} of {len(events)} events")
