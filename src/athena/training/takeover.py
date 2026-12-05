"""Human-first takeover state machine with correction context."""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass
from enum import StrEnum
from math import isfinite
from typing import Any


class Driver(StrEnum):
    AGENT = "agent"
    HUMAN = "human"
    RELEASED = "released"


@dataclass(frozen=True)
class ActionSample:
    timestamp: float
    action: dict[str, Any]


@dataclass(frozen=True)
class TakeoverEvent:
    started_at: float
    lead_up: tuple[ActionSample, ...]


class TakeoverController:
    def __init__(self, *, quiet_seconds: float = 0.75, lead_up_seconds: float = 5.0) -> None:
        if quiet_seconds < 0 or lead_up_seconds <= 0:
            raise ValueError("takeover timing must be positive")
        self.quiet_seconds = quiet_seconds
        self.lead_up_seconds = lead_up_seconds
        self.driver = Driver.AGENT
        self._last_human_input: float | None = None
        self._history: deque[ActionSample] = deque(maxlen=600)
        self.events: list[TakeoverEvent] = []

    def record_agent_action(self, now: float, action: dict[str, Any]) -> None:
        _finite_time(now)
        self._history.append(ActionSample(now, dict(action)))
        self._trim(now)

    def update(self, now: float, *, human_active: bool, agent_input_allowed: bool) -> Driver:
        _finite_time(now)
        self._trim(now)
        if human_active:
            self._last_human_input = now
            if self.driver is not Driver.HUMAN:
                self.driver = Driver.HUMAN
                self.events.append(TakeoverEvent(now, tuple(self._history)))
            return self.driver
        if not agent_input_allowed:
            self.driver = Driver.RELEASED
            return self.driver
        if self.driver is Driver.RELEASED:
            return self.driver
        if self.driver is Driver.HUMAN and self._last_human_input is not None:
            if now - self._last_human_input >= self.quiet_seconds:
                self.driver = Driver.AGENT
        return self.driver

    def arm_agent(self, *, human_active: bool, agent_input_allowed: bool) -> Driver:
        """Explicitly re-arm after a focus-loss, stop, menu, or uncertain state."""
        if human_active or not agent_input_allowed:
            raise ValueError("agent cannot be armed while human input is active or input is disallowed")
        self._last_human_input = None
        self.driver = Driver.AGENT
        return self.driver

    def _trim(self, now: float) -> None:
        while self._history and now - self._history[0].timestamp > self.lead_up_seconds:
            self._history.popleft()


def _finite_time(now: float) -> None:
    if not isfinite(now):
        raise ValueError("time must be finite")
