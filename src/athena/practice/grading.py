"""Practice-range scoring and graduation thresholds."""

from __future__ import annotations

from dataclasses import dataclass
from math import isfinite


@dataclass(frozen=True)
class Box:
    x: float
    y: float
    width: float
    height: float

    def __post_init__(self) -> None:
        if not all(isfinite(value) for value in (self.x, self.y, self.width, self.height)):
            raise ValueError("box coordinates must be finite")
        if self.width <= 0 or self.height <= 0:
            raise ValueError("box dimensions must be positive")


def intersection_over_union(left: Box, right: Box) -> float:
    x1 = max(left.x, right.x)
    y1 = max(left.y, right.y)
    x2 = min(left.x + left.width, right.x + right.width)
    y2 = min(left.y + left.height, right.y + right.height)
    intersection = max(0.0, x2 - x1) * max(0.0, y2 - y1)
    union = left.width * left.height + right.width * right.height - intersection
    return intersection / union


@dataclass
class Graduation:
    minimum_samples: int = 300
    required_agreement: float = 0.97
    passed: int = 0
    total: int = 0

    def add_numeric(self, actual: float, expected: float, tolerance: float) -> bool:
        if tolerance < 0 or not all(isfinite(value) for value in (actual, expected, tolerance)):
            raise ValueError("reading and tolerance must be finite; tolerance cannot be negative")
        return self.add(abs(actual - expected) <= tolerance)

    def add(self, agrees: bool) -> bool:
        self.total += 1
        self.passed += int(agrees)
        return agrees

    @property
    def agreement(self) -> float:
        return self.passed / self.total if self.total else 0.0

    @property
    def graduated(self) -> bool:
        return self.total >= self.minimum_samples and self.agreement >= self.required_agreement
