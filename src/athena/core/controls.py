"""Device discovery, verified abstract bindings, and look calibration."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from enum import StrEnum
from math import isfinite
from typing import Iterable


class DeviceFamily(StrEnum):
    XBOX = "xbox"
    PLAYSTATION = "playstation"
    KEYBOARD_MOUSE = "keyboard_mouse"
    UNKNOWN = "unknown"


class BindingSource(StrEnum):
    SETTINGS = "settings"
    PROMPT = "prompt"
    DEMONSTRATION = "demonstration"
    SAFE_PROBE = "safe_probe"


@dataclass(frozen=True)
class Binding:
    action: str
    physical_input: str
    source: BindingSource
    verified: bool = False


@dataclass(frozen=True)
class LookCalibration:
    input_amount: float
    pixels_moved: float
    duration_seconds: float

    @property
    def pixels_per_input_second(self) -> float:
        if self.input_amount == 0 or self.duration_seconds <= 0:
            raise ValueError("look calibration requires non-zero input and positive duration")
        return self.pixels_moved / self.input_amount / self.duration_seconds


class ControlProfile:
    def __init__(self, family: DeviceFamily, required_actions: Iterable[str]) -> None:
        self.family = family
        self.required_actions = frozenset(_clean_action(action) for action in required_actions)
        self._bindings: dict[str, Binding] = {}

    def bind(self, binding: Binding) -> None:
        action = _clean_action(binding.action)
        physical = binding.physical_input.strip()
        if not physical or len(physical) > 80:
            raise ValueError("physical input must be 1-80 characters")
        self._bindings[action] = Binding(action, physical, binding.source, binding.verified)

    def verify(self, action: str) -> None:
        action = _clean_action(action)
        binding = self._bindings.get(action)
        if binding is None:
            raise KeyError(action)
        self._bindings[action] = Binding(
            action=binding.action,
            physical_input=binding.physical_input,
            source=binding.source,
            verified=True,
        )

    @property
    def ready(self) -> bool:
        return all(self._bindings.get(action, Binding(action, "", BindingSource.SAFE_PROBE)).verified for action in self.required_actions)

    @property
    def missing(self) -> tuple[str, ...]:
        return tuple(sorted(action for action in self.required_actions if not self._bindings.get(action) or not self._bindings[action].verified))

    def as_dict(self) -> dict[str, object]:
        return {
            "device_family": self.family.value,
            "required_actions": sorted(self.required_actions),
            "bindings": {key: asdict(value) for key, value in sorted(self._bindings.items())},
        }


def detect_device_from_prompt(text: str) -> DeviceFamily:
    normalized = " ".join(text.upper().split())
    if any(token in normalized for token in ("CROSS", "CIRCLE", "SQUARE", "TRIANGLE", "L1", "R1")):
        return DeviceFamily.PLAYSTATION
    if any(token in normalized for token in ("BUTTON A", "BUTTON B", "BUTTON X", "BUTTON Y", "LB", "RB")):
        return DeviceFamily.XBOX
    if any(token in normalized for token in ("PRESS ENTER", "PRESS SPACE", "LEFT MOUSE", "RIGHT MOUSE")):
        return DeviceFamily.KEYBOARD_MOUSE
    return DeviceFamily.UNKNOWN


def average_look_response(samples: Iterable[LookCalibration]) -> float:
    values = [sample.pixels_per_input_second for sample in samples]
    if not values or not all(isfinite(value) for value in values):
        raise ValueError("at least one finite calibration is required")
    return sum(values) / len(values)


def _clean_action(action: str) -> str:
    cleaned = action.strip().lower().replace(" ", "_")
    if not cleaned or len(cleaned) > 48 or not all(char.isalnum() or char == "_" for char in cleaned):
        raise ValueError("action must be a simple 1-48 character identifier")
    return cleaned
