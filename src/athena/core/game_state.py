"""Hold-time game-state detection with fail-closed input permission."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from math import isfinite
from typing import Mapping


class GamePhase(StrEnum):
    PLAY = "play"
    CUTSCENE = "cutscene"
    LOADING = "loading"
    MENU = "menu"
    DOWN = "down"
    MISSION_END = "mission_end"
    UNCERTAIN = "uncertain"


@dataclass(frozen=True)
class GameState:
    phase: GamePhase
    confidence: float
    since: float

    @property
    def input_allowed(self) -> bool:
        return self.phase is GamePhase.PLAY


DEFAULT_HOLDS: dict[GamePhase, float] = {
    GamePhase.PLAY: 0.20,
    GamePhase.CUTSCENE: 0.50,
    GamePhase.LOADING: 0.35,
    GamePhase.MENU: 0.20,
    GamePhase.DOWN: 0.20,
    GamePhase.MISSION_END: 0.20,
}


class GameStateDetector:
    """Accepts normalized clue scores and changes state only after a hold.

    Any invalid, tied, or weak observation is treated as uncertain. Input is
    therefore allowed only after PLAY itself has remained convincing.
    """

    def __init__(
        self,
        *,
        holds: Mapping[GamePhase, float] | None = None,
        minimum_confidence: float = 0.60,
        ambiguity_margin: float = 0.08,
    ) -> None:
        self.holds = dict(DEFAULT_HOLDS if holds is None else holds)
        self.minimum_confidence = minimum_confidence
        self.ambiguity_margin = ambiguity_margin
        self._state = GameState(GamePhase.UNCERTAIN, 0.0, 0.0)
        self._candidate = GamePhase.UNCERTAIN
        self._candidate_since = 0.0

    @property
    def state(self) -> GameState:
        return self._state

    def update(self, now: float, clues: Mapping[GamePhase | str, float]) -> GameState:
        if not isfinite(now):
            raise ValueError("now must be finite")
        scores: list[tuple[float, GamePhase]] = []
        for raw_phase, raw_score in clues.items():
            try:
                phase = raw_phase if isinstance(raw_phase, GamePhase) else GamePhase(raw_phase)
            except ValueError:
                continue
            score = float(raw_score)
            if phase is not GamePhase.UNCERTAIN and isfinite(score):
                scores.append((max(0.0, min(1.0, score)), phase))
        scores.sort(reverse=True, key=lambda item: item[0])
        if not scores:
            return self._become_uncertain(now)
        best_score, best_phase = scores[0]
        second_score = scores[1][0] if len(scores) > 1 else 0.0
        if best_score < self.minimum_confidence or best_score - second_score < self.ambiguity_margin:
            return self._become_uncertain(now)
        if best_phase != self._candidate:
            self._candidate = best_phase
            self._candidate_since = now
        held = max(0.0, now - self._candidate_since)
        if held >= self.holds.get(best_phase, 0.25):
            if self._state.phase is not best_phase:
                self._state = GameState(best_phase, best_score, self._candidate_since)
            else:
                self._state = GameState(best_phase, best_score, self._state.since)
        elif self._state.phase is GamePhase.PLAY and best_phase is not GamePhase.PLAY:
            # Do not keep sending input while a non-play phase is accumulating.
            self._state = GameState(GamePhase.UNCERTAIN, best_score, now)
        return self._state

    def _become_uncertain(self, now: float) -> GameState:
        self._candidate = GamePhase.UNCERTAIN
        self._candidate_since = now
        if self._state.phase is not GamePhase.UNCERTAIN:
            self._state = GameState(GamePhase.UNCERTAIN, 0.0, now)
        return self._state
