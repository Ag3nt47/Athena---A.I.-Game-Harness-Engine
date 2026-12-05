"""Parse the practice range's bounded newline-delimited truth feed."""

from __future__ import annotations

import json
from dataclasses import dataclass
from math import isfinite
from typing import Any


MAX_TRUTH_LINE_BYTES = 64 * 1024
MAX_OBJECTS = 256


@dataclass(frozen=True)
class TruthObject:
    id: str
    kind: str
    distance_m: float
    screen_box: tuple[float, float, float, float]


@dataclass(frozen=True)
class TruthFrame:
    timestamp: float
    game_state: str
    player_position: tuple[float, float, float]
    facing_deg: float
    shields: float
    ammo: int
    objects: tuple[TruthObject, ...]
    screenshot: str | None = None


def parse_truth_line(line: bytes | str) -> TruthFrame:
    encoded = line if isinstance(line, bytes) else line.encode("utf-8")
    if len(encoded) > MAX_TRUTH_LINE_BYTES:
        raise ValueError("truth line exceeds its size limit")
    try:
        raw = json.loads(encoded)
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise ValueError(f"invalid truth JSON: {error}") from error
    if not isinstance(raw, dict):
        raise ValueError("truth frame must be an object")
    objects_raw = raw.get("objects", [])
    if not isinstance(objects_raw, list) or len(objects_raw) > MAX_OBJECTS:
        raise ValueError("truth objects must be a bounded list")
    objects = tuple(_object(item) for item in objects_raw)
    position = _number_tuple(raw.get("player_position"), 3, "player_position")
    timestamp = _number(raw.get("timestamp"), "timestamp")
    facing = _number(raw.get("facing_deg"), "facing_deg")
    shields = _number(raw.get("shields"), "shields")
    ammo = raw.get("ammo")
    if not isinstance(ammo, int) or ammo < 0:
        raise ValueError("ammo must be a non-negative integer")
    state = raw.get("game_state")
    if state not in {"play", "cutscene", "loading", "menu", "down", "mission_end"}:
        raise ValueError("unsupported game_state")
    screenshot = raw.get("screenshot")
    if screenshot is not None and (not isinstance(screenshot, str) or len(screenshot) > 240):
        raise ValueError("screenshot must be a bounded relative name")
    if screenshot is not None and (screenshot in {"", ".", ".."} or "/" in screenshot or "\\" in screenshot):
        raise ValueError("screenshot must be a filename, not a path")
    return TruthFrame(timestamp, state, position, facing, shields, ammo, objects, screenshot)


def _object(raw: Any) -> TruthObject:
    if not isinstance(raw, dict):
        raise ValueError("truth object must be an object")
    identifier = raw.get("id")
    kind = raw.get("kind")
    if not isinstance(identifier, str) or not identifier or len(identifier) > 80:
        raise ValueError("truth object id is invalid")
    if not isinstance(kind, str) or not kind or len(kind) > 80:
        raise ValueError("truth object kind is invalid")
    return TruthObject(
        identifier,
        kind,
        _number(raw.get("distance_m"), "distance_m"),
        _number_tuple(raw.get("screen_box"), 4, "screen_box"),
    )


def _number(raw: Any, name: str) -> float:
    if not isinstance(raw, (int, float)) or not isfinite(float(raw)):
        raise ValueError(f"{name} must be a finite number")
    return float(raw)


def _number_tuple(raw: Any, length: int, name: str) -> tuple[float, ...]:
    if not isinstance(raw, list) or len(raw) != length:
        raise ValueError(f"{name} must contain {length} numbers")
    return tuple(_number(value, name) for value in raw)
