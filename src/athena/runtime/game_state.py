"""Connect ordered capture frames to Athena's fail-closed game-state detector."""

from __future__ import annotations

import threading
from collections.abc import Mapping
from math import isfinite

from athena.core.game_state import GamePhase, GameState, GameStateDetector

from .capture import CapturedFrame


class RuntimeGameState:
    """Thread-safe state source that rejects stale or repeated frames."""

    def __init__(self, detector: GameStateDetector | None = None) -> None:
        self._detector = detector or GameStateDetector()
        self._lock = threading.RLock()
        self._last_sequence = 0
        self._last_timestamp = 0.0

    @property
    def state(self) -> GameState:
        with self._lock:
            return self._detector.state

    def update(
        self,
        frame: CapturedFrame,
        clues: Mapping[GamePhase | str, float],
    ) -> GameState:
        if not isinstance(frame, CapturedFrame):
            raise TypeError("frame must be a CapturedFrame")
        with self._lock:
            if (
                frame.sequence <= self._last_sequence
                or frame.captured_at < self._last_timestamp
            ):
                return self._fail_closed(max(frame.captured_at, self._last_timestamp))
            self._last_sequence = frame.sequence
            self._last_timestamp = frame.captured_at
            return self._detector.update(frame.captured_at, clues)

    def capture_failed(self, now: float) -> GameState:
        """Revoke input permission when capture is absent or untrustworthy."""

        with self._lock:
            try:
                timestamp = float(now)
            except (TypeError, ValueError, OverflowError):
                timestamp = self._last_timestamp
            if not isfinite(timestamp):
                timestamp = self._last_timestamp
            return self._fail_closed(max(timestamp, self._last_timestamp))

    def _fail_closed(self, now: float) -> GameState:
        return self._detector.update(now, {})
