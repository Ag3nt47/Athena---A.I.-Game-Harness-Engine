"""Deterministic tactical calculations shared by the agent and HUD."""

from __future__ import annotations

from dataclasses import dataclass
from math import atan2, ceil, degrees, isfinite, radians, tan


@dataclass(frozen=True)
class Estimate:
    value: float
    confidence: float
    source: str

    def __post_init__(self) -> None:
        if not isfinite(self.value) or not 0 <= self.confidence <= 1 or not self.source:
            raise ValueError("estimate requires a finite value, confidence in [0, 1], and source")


def range_from_height(*, box_height_px: float, screen_height_px: float, vertical_fov_deg: float, real_height_m: float) -> Estimate:
    _positive(box_height_px, screen_height_px, vertical_fov_deg, real_height_m)
    angular_height = vertical_fov_deg * box_height_px / screen_height_px
    if angular_height >= 179:
        raise ValueError("apparent height is outside the supported projection")
    distance = real_height_m / (2 * tan(radians(angular_height) / 2))
    confidence = max(0.1, min(1.0, box_height_px / 120.0))
    return Estimate(distance, confidence, "apparent_height")


def lead_degrees(*, range_m: float, projectile_speed_m_s: float, target_lateral_speed_m_s: float) -> Estimate:
    _positive(range_m, projectile_speed_m_s)
    if not isfinite(target_lateral_speed_m_s):
        raise ValueError("target speed must be finite")
    flight_time = range_m / projectile_speed_m_s
    offset = target_lateral_speed_m_s * flight_time
    return Estimate(degrees(atan2(offset, range_m)), 0.75, "tracked_motion_and_pack_speed")


def shots_to_kill(*, target_effective_health: float, damage_per_shot: float) -> int:
    _positive(target_effective_health, damage_per_shot)
    return ceil(target_effective_health / damage_per_shot)


def time_to_kill_seconds(*, shots: int, rounds_per_second: float) -> Estimate:
    if not isinstance(shots, int) or shots <= 0:
        raise ValueError("shots must be a positive integer")
    _positive(rounds_per_second)
    return Estimate(max(0, shots - 1) / rounds_per_second, 0.85, "pack_tables")


def threat_score(*, type_weight: float, range_m: float, facing_weight: float, firing: bool) -> Estimate:
    _positive(type_weight, range_m)
    if not isfinite(facing_weight) or facing_weight < 0:
        raise ValueError("facing weight must be finite and non-negative")
    score = type_weight * facing_weight * (1.5 if firing else 1.0) / max(range_m, 1.0)
    return Estimate(score, 0.70, "detector_and_pack_tables")


def _positive(*values: float) -> None:
    if not values or any(not isfinite(value) or value <= 0 for value in values):
        raise ValueError("values must be finite and positive")
