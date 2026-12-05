"""Slow lessons, fast rules, and evidence-gated transfer between games."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any


class LessonStatus(StrEnum):
    CANDIDATE = "candidate"
    PROVEN = "proven"
    FAILED = "failed"


@dataclass
class ResultCount:
    successes: int = 0
    failures: int = 0

    def status(self) -> LessonStatus:
        total = self.successes + self.failures
        rate = self.successes / total if total else 0.0
        if self.successes >= 3 and rate >= 0.70:
            return LessonStatus.PROVEN
        if self.failures >= 3 and rate <= 0.30:
            return LessonStatus.FAILED
        return LessonStatus.CANDIDATE


@dataclass
class Lesson:
    id: str
    text: str
    tags: tuple[str, ...]
    kit: str
    learned_in: str
    origin: str
    fast: dict[str, Any] | None = None
    results: dict[str, ResultCount] = field(default_factory=dict)
    human_directed: bool = False

    def record(self, game: str, *, success: bool) -> LessonStatus:
        counts = self.results.setdefault(game, ResultCount())
        if success:
            counts.successes += 1
        else:
            counts.failures += 1
        return counts.status()

    def status_in(self, game: str) -> LessonStatus:
        if self.human_directed and game == self.learned_in:
            return LessonStatus.PROVEN
        return self.results.get(game, ResultCount()).status()

    @property
    def proven_games(self) -> tuple[str, ...]:
        return tuple(sorted(game for game, counts in self.results.items() if counts.status() is LessonStatus.PROVEN))

    @property
    def genre_proven(self) -> bool:
        return len(self.proven_games) >= 2

    def transferable_to(self, game: str, *, kit: str) -> bool:
        return kit == self.kit and game != self.learned_in and bool(self.proven_games)

    def compile_fast(self, game: str) -> dict[str, Any]:
        if self.fast is None:
            raise ValueError("lesson has no fast rule form")
        if self.status_in(game) is not LessonStatus.PROVEN and not self.genre_proven:
            raise ValueError("lesson has not proven out for fast memory")
        return dict(self.fast)
