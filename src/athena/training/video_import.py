"""Bounded, offline timeline and encounter selection for imported videos."""

from __future__ import annotations

from dataclasses import dataclass
from math import isfinite
from typing import Iterable


@dataclass(frozen=True)
class TimelineEvent:
    timestamp: float
    kind: str
    detail: str
    confidence: float

    def __post_init__(self) -> None:
        if not isfinite(self.timestamp) or self.timestamp < 0:
            raise ValueError("timeline timestamp must be finite and non-negative")
        if not self.kind or len(self.kind) > 80 or len(self.detail) > 500:
            raise ValueError("timeline event text is invalid")
        if not 0 <= self.confidence <= 1:
            raise ValueError("timeline confidence must be in [0, 1]")


def group_encounters(events: Iterable[TimelineEvent], *, gap_seconds: float = 12.0) -> tuple[tuple[TimelineEvent, ...], ...]:
    if gap_seconds <= 0:
        raise ValueError("gap_seconds must be positive")
    ordered = sorted(events, key=lambda event: event.timestamp)
    groups: list[list[TimelineEvent]] = []
    for event in ordered:
        if not groups or event.timestamp - groups[-1][-1].timestamp > gap_seconds:
            groups.append([event])
        else:
            groups[-1].append(event)
    return tuple(tuple(group) for group in groups)


def choose_frame_times(events: Iterable[TimelineEvent], *, budget: int) -> tuple[float, ...]:
    if budget <= 0 or budget > 500:
        raise ValueError("frame budget must be between 1 and 500")
    times = sorted({event.timestamp for event in events})
    if len(times) <= budget:
        return tuple(times)
    if budget == 1:
        return (times[len(times) // 2],)
    step = (len(times) - 1) / (budget - 1)
    return tuple(times[round(index * step)] for index in range(budget))


def supported_video(width: int, height: int, supported_ratios: Iterable[tuple[int, int]]) -> bool:
    if width <= 0 or height <= 0:
        return False
    ratio = width / height
    return any(right > 0 and abs(ratio - left / right) <= 0.02 for left, right in supported_ratios)
