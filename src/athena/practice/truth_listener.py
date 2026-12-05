"""Parse the practice range's bounded newline-delimited truth feed."""

from __future__ import annotations

import ipaddress
import json
import socket
from dataclasses import dataclass
from math import isfinite
from typing import Any

from athena.practice.evidence_role import EvidenceRole, require_private_role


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
    if timestamp < 0:
        raise ValueError("timestamp must be non-negative")
    facing = _number(raw.get("facing_deg"), "facing_deg")
    shields = _number(raw.get("shields"), "shields")
    if not 0 <= facing < 360:
        raise ValueError("facing_deg must be at least zero and less than 360")
    if not 0 <= shields <= 100:
        raise ValueError("shields must be between zero and 100")
    ammo = raw.get("ammo")
    if isinstance(ammo, bool) or not isinstance(ammo, int) or ammo < 0:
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


def parse_truth_datagram(datagram: bytes) -> TruthFrame:
    """Parse the Unity player's single-line loopback UDP answer-key packet."""

    if not isinstance(datagram, bytes):
        raise TypeError("truth datagram must be bytes")
    if not datagram.endswith(b"\n") or b"\n" in datagram[:-1]:
        raise ValueError("truth datagram must contain exactly one newline-terminated frame")
    return parse_truth_line(datagram[:-1])


class LoopbackTruthReceiver:
    """A role-gated UDP receiver that cannot bind beyond loopback."""

    def __init__(
        self,
        port: int,
        *,
        role: EvidenceRole,
        host: str = "127.0.0.1",
    ) -> None:
        require_private_role(role)
        if (
            isinstance(port, bool)
            or not isinstance(port, int)
            or not 0 <= port <= 65535
        ):
            raise ValueError("truth port must be between 0 and 65535")
        try:
            address = ipaddress.ip_address(host)
        except ValueError as error:
            raise ValueError("truth host must be a numeric loopback address") from error
        if not address.is_loopback:
            raise ValueError("truth receiver may bind only to loopback")
        family = socket.AF_INET6 if address.version == 6 else socket.AF_INET
        self._socket = socket.socket(family, socket.SOCK_DGRAM)
        try:
            self._socket.bind((host, port))
        except Exception:
            self._socket.close()
            raise

    @property
    def port(self) -> int:
        return int(self._socket.getsockname()[1])

    def receive(self, timeout: float | None = None) -> TruthFrame:
        if timeout is not None and (not isfinite(timeout) or timeout <= 0):
            raise ValueError("timeout must be a positive finite number")
        self._socket.settimeout(timeout)
        datagram, _sender = self._socket.recvfrom(MAX_TRUTH_LINE_BYTES + 1)
        if len(datagram) > MAX_TRUTH_LINE_BYTES:
            raise ValueError("truth datagram exceeds its size limit")
        return parse_truth_datagram(datagram)

    def close(self) -> None:
        self._socket.close()

    def __enter__(self) -> "LoopbackTruthReceiver":
        return self

    def __exit__(self, *_: object) -> None:
        self.close()


def _object(raw: Any) -> TruthObject:
    if not isinstance(raw, dict):
        raise ValueError("truth object must be an object")
    identifier = raw.get("id")
    kind = raw.get("kind")
    if not isinstance(identifier, str) or not identifier or len(identifier) > 80:
        raise ValueError("truth object id is invalid")
    if not isinstance(kind, str) or not kind or len(kind) > 80:
        raise ValueError("truth object kind is invalid")
    distance = _number(raw.get("distance_m"), "distance_m")
    screen_box = _number_tuple(raw.get("screen_box"), 4, "screen_box")
    if distance < 0:
        raise ValueError("distance_m must be non-negative")
    if (
        screen_box[0] < 0
        or screen_box[1] < 0
        or screen_box[2] <= 0
        or screen_box[3] <= 0
    ):
        raise ValueError("screen_box must have a non-negative origin and positive dimensions")
    return TruthObject(
        identifier,
        kind,
        distance,
        screen_box,
    )


def _number(raw: Any, name: str) -> float:
    if (
        isinstance(raw, bool)
        or not isinstance(raw, (int, float))
        or not isfinite(float(raw))
    ):
        raise ValueError(f"{name} must be a finite number")
    return float(raw)


def _number_tuple(raw: Any, length: int, name: str) -> tuple[float, ...]:
    if not isinstance(raw, list) or len(raw) != length:
        raise ValueError(f"{name} must contain {length} numbers")
    return tuple(_number(value, name) for value in raw)
