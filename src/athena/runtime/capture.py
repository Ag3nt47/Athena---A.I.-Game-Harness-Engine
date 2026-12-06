"""Bounded screen capture with a dependency-free Windows GDI backend."""

from __future__ import annotations

import ctypes
import sys
import threading
import time
from dataclasses import dataclass
from math import isfinite
from typing import Callable, Protocol


MAX_CAPTURE_PIXELS = 4096 * 2160


class CaptureError(RuntimeError):
    """Capture failed or returned data that cannot be trusted."""


@dataclass(frozen=True, slots=True)
class ScreenRegion:
    x: int
    y: int
    width: int
    height: int

    def __post_init__(self) -> None:
        values = (self.x, self.y, self.width, self.height)
        if any(type(value) is not int for value in values):
            raise TypeError("screen-region values must be integers")
        if any(not -(2**31) <= value < 2**31 for value in values):
            raise ValueError("screen-region values must fit signed 32-bit coordinates")
        if self.width <= 0 or self.height <= 0:
            raise ValueError("screen-region dimensions must be positive")
        if self.width * self.height > MAX_CAPTURE_PIXELS:
            raise ValueError("screen region exceeds the capture pixel limit")


@dataclass(frozen=True, slots=True)
class CapturedFrame:
    sequence: int
    captured_at: float
    region: ScreenRegion
    bgra: bytes

    def __post_init__(self) -> None:
        if type(self.sequence) is not int or self.sequence < 1:
            raise ValueError("frame sequence must be a positive integer")
        if type(self.captured_at) not in (int, float) or not isfinite(self.captured_at):
            raise ValueError("frame timestamp must be finite")
        if not isinstance(self.bgra, bytes):
            raise TypeError("frame pixels must be immutable bytes")
        expected = self.region.width * self.region.height * 4
        if len(self.bgra) != expected:
            raise ValueError("frame must contain packed BGRA pixels")


class CaptureBackend(Protocol):
    def capture_bgra(self, region: ScreenRegion) -> bytes: ...


class CaptureSession:
    """Serialize captures and assign a monotonic sequence and timestamp."""

    def __init__(
        self,
        backend: CaptureBackend,
        *,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        if not callable(getattr(backend, "capture_bgra", None)):
            raise TypeError("capture backend must provide capture_bgra(region)")
        self._backend = backend
        self._clock = clock
        self._lock = threading.Lock()
        self._sequence = 0
        self._last_timestamp = float("-inf")

    def capture(self, region: ScreenRegion) -> CapturedFrame:
        if not isinstance(region, ScreenRegion):
            raise TypeError("region must be a ScreenRegion")
        with self._lock:
            try:
                pixels = self._backend.capture_bgra(region)
            except CaptureError:
                raise
            except Exception as exc:
                raise CaptureError("screen capture backend failed") from exc
            try:
                captured_at = float(self._clock())
            except (TypeError, ValueError, OverflowError) as exc:
                raise CaptureError("capture clock returned an invalid timestamp") from exc
            if not isfinite(captured_at):
                raise CaptureError("capture clock returned a non-finite timestamp")
            if captured_at < self._last_timestamp:
                raise CaptureError("capture clock moved backwards")
            if not isinstance(pixels, bytes):
                raise CaptureError("screen capture returned mutable or non-byte pixels")
            expected = region.width * region.height * 4
            if len(pixels) != expected:
                raise CaptureError("screen capture returned an unexpected byte count")
            self._sequence += 1
            self._last_timestamp = captured_at
            return CapturedFrame(self._sequence, captured_at, region, pixels)


class _BitmapInfoHeader(ctypes.Structure):
    _fields_ = [
        ("biSize", ctypes.c_uint32),
        ("biWidth", ctypes.c_int32),
        ("biHeight", ctypes.c_int32),
        ("biPlanes", ctypes.c_uint16),
        ("biBitCount", ctypes.c_uint16),
        ("biCompression", ctypes.c_uint32),
        ("biSizeImage", ctypes.c_uint32),
        ("biXPelsPerMeter", ctypes.c_int32),
        ("biYPelsPerMeter", ctypes.c_int32),
        ("biClrUsed", ctypes.c_uint32),
        ("biClrImportant", ctypes.c_uint32),
    ]


class _BitmapInfo(ctypes.Structure):
    _fields_ = [
        ("bmiHeader", _BitmapInfoHeader),
        ("bmiColors", ctypes.c_uint32 * 3),
    ]


class WindowsGdiCapture:
    """Capture a bounded desktop region through GDI as top-down BGRA."""

    _SRCCOPY = 0x00CC0020
    _CAPTUREBLT = 0x40000000
    _DIB_RGB_COLORS = 0
    _BI_RGB = 0
    _HGDI_ERROR = ctypes.c_void_p(-1).value

    def __init__(self) -> None:
        if sys.platform != "win32":
            raise OSError("Windows GDI capture is available only on Windows")
        self._user32 = ctypes.WinDLL("user32", use_last_error=True)
        self._gdi32 = ctypes.WinDLL("gdi32", use_last_error=True)
        self._configure_calls()

    def _configure_calls(self) -> None:
        self._user32.GetDC.argtypes = [ctypes.c_void_p]
        self._user32.GetDC.restype = ctypes.c_void_p
        self._user32.ReleaseDC.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
        self._user32.ReleaseDC.restype = ctypes.c_int
        self._gdi32.CreateCompatibleDC.argtypes = [ctypes.c_void_p]
        self._gdi32.CreateCompatibleDC.restype = ctypes.c_void_p
        self._gdi32.CreateDIBSection.argtypes = [
            ctypes.c_void_p,
            ctypes.POINTER(_BitmapInfo),
            ctypes.c_uint,
            ctypes.POINTER(ctypes.c_void_p),
            ctypes.c_void_p,
            ctypes.c_uint32,
        ]
        self._gdi32.CreateDIBSection.restype = ctypes.c_void_p
        self._gdi32.SelectObject.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
        self._gdi32.SelectObject.restype = ctypes.c_void_p
        self._gdi32.BitBlt.argtypes = [
            ctypes.c_void_p,
            ctypes.c_int,
            ctypes.c_int,
            ctypes.c_int,
            ctypes.c_int,
            ctypes.c_void_p,
            ctypes.c_int,
            ctypes.c_int,
            ctypes.c_uint32,
        ]
        self._gdi32.BitBlt.restype = ctypes.c_int
        self._gdi32.DeleteObject.argtypes = [ctypes.c_void_p]
        self._gdi32.DeleteObject.restype = ctypes.c_int
        self._gdi32.DeleteDC.argtypes = [ctypes.c_void_p]
        self._gdi32.DeleteDC.restype = ctypes.c_int

    def capture_bgra(self, region: ScreenRegion) -> bytes:
        if not isinstance(region, ScreenRegion):
            raise TypeError("region must be a ScreenRegion")
        screen_dc = self._user32.GetDC(None)
        if not screen_dc:
            raise CaptureError("GetDC failed")
        memory_dc = None
        bitmap = None
        previous = None
        try:
            memory_dc = self._gdi32.CreateCompatibleDC(screen_dc)
            if not memory_dc:
                raise CaptureError("CreateCompatibleDC failed")
            info = _BitmapInfo()
            info.bmiHeader.biSize = ctypes.sizeof(_BitmapInfoHeader)
            info.bmiHeader.biWidth = region.width
            info.bmiHeader.biHeight = -region.height
            info.bmiHeader.biPlanes = 1
            info.bmiHeader.biBitCount = 32
            info.bmiHeader.biCompression = self._BI_RGB
            bits = ctypes.c_void_p()
            bitmap = self._gdi32.CreateDIBSection(
                screen_dc,
                ctypes.byref(info),
                self._DIB_RGB_COLORS,
                ctypes.byref(bits),
                None,
                0,
            )
            if not bitmap or not bits.value:
                raise CaptureError("CreateDIBSection failed")
            previous = self._gdi32.SelectObject(memory_dc, bitmap)
            if not previous or previous == self._HGDI_ERROR:
                raise CaptureError("SelectObject failed")
            copied = self._gdi32.BitBlt(
                memory_dc,
                0,
                0,
                region.width,
                region.height,
                screen_dc,
                region.x,
                region.y,
                self._SRCCOPY | self._CAPTUREBLT,
            )
            if not copied:
                raise CaptureError("BitBlt failed")
            return ctypes.string_at(bits, region.width * region.height * 4)
        finally:
            if previous and previous != self._HGDI_ERROR and memory_dc:
                self._gdi32.SelectObject(memory_dc, previous)
            if bitmap:
                self._gdi32.DeleteObject(bitmap)
            if memory_dc:
                self._gdi32.DeleteDC(memory_dc)
            self._user32.ReleaseDC(None, screen_dc)
