"""Validate evidence emitted by Athena's Unity practice range.

Ground truth is deliberately available only to the grader and trainer.  The
playing agent receives the captured picture and sound through a separate
runtime path; it must never open this module's run readers.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from math import isclose, isfinite
from pathlib import Path
from typing import Any, Iterable

from athena.practice.evidence_role import EvidenceRole, require_private_role
from athena.practice.grading import Box
from athena.practice.truth_listener import (
    MAX_TRUTH_LINE_BYTES,
    TruthFrame,
    parse_truth_line,
)


KNOWN_DRILLS = (
    "look",
    "move",
    "static_targets",
    "moving_targets",
    "friend_or_foe",
    "pickups",
    "use_switch",
    "survive",
    "heavy",
    "mission",
)
REQUIRED_HUD_REGIONS = frozenset(
    {
        "objective",
        "shields",
        "health",
        "ammo",
        "reticle",
        "tracker",
        "prompt",
        "objective_marker",
    }
)
ALLOWED_GAME_STATES = frozenset(
    {"play", "cutscene", "loading", "menu", "down", "mission_end"}
)
MAX_METADATA_BYTES = 256 * 1024
MAX_TRUTH_FRAMES = 500_000
MAX_RESULTS = 10_000
MAX_RESULT_LINE_BYTES = 16 * 1024
MAX_FRAME_BYTES = 64 * 1024 * 1024
PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"


@dataclass(frozen=True)
class RunMetadata:
    format_version: int
    created_utc: str
    seed: int
    drill: str
    truth_hz: int
    frame_hz: int


@dataclass(frozen=True)
class HudLayout:
    format_version: int
    coordinate_space: str
    regions: dict[str, Box]


@dataclass(frozen=True)
class DrillResult:
    drill: str
    seed: int
    completed: bool
    time_seconds: float
    shots: int
    hits: int
    accuracy: float
    friendly_hits: int
    times_down: int


@dataclass(frozen=True)
class PracticePack:
    directory: Path
    pack_id: str
    truth_hz: int
    drills: tuple[str, ...]
    hud_layout: HudLayout
    states: frozenset[str]
    minimum_samples: int
    required_agreement: float

    @classmethod
    def load(cls, directory: Path | str) -> "PracticePack":
        root = _real_directory(Path(directory), "practice pack")
        pack = _read_json_object(root / "pack.json")
        if pack.get("format_version") != 1 or pack.get("id") != "practice-range":
            raise ValueError("unsupported practice pack identity")
        policy = _object(pack.get("observation_policy"), "observation_policy")
        agent_inputs = _string_tuple(policy.get("agent"), "agent observation policy")
        if agent_inputs != ("screen", "sound"):
            raise ValueError("the playing agent must receive only screen and sound")
        private_inputs = {
            "truth_file",
            "truth_udp",
            "results",
            "hud_layout",
            "labelled_frames",
        }
        for role in (EvidenceRole.GRADER.value, EvidenceRole.TRAINER.value):
            allowed = set(_string_tuple(policy.get(role), f"{role} observation policy"))
            if not private_inputs.issubset(allowed):
                raise ValueError(f"{role} cannot access every private evidence output")
        truth = _object(pack.get("truth"), "truth")
        if truth.get("file") != "truth.jsonl" or truth.get("udp_host") != "127.0.0.1":
            raise ValueError("truth transport must use the run file and IPv4 loopback")
        truth_hz = _integer(truth.get("frequency_hz"), "truth frequency")
        if truth_hz != 30:
            raise ValueError("the practice truth contract must be 30 Hz")
        drills = _string_tuple(pack.get("drills"), "drills")
        if drills != KNOWN_DRILLS:
            raise ValueError("practice pack drill order differs from the Unity range")
        outputs = _object(pack.get("outputs"), "outputs")
        if outputs != {
            "results": "results.jsonl",
            "hud_layout": "hud_layout.json",
            "frames": "frames",
        }:
            raise ValueError("practice pack output paths differ from the Unity range")

        states_raw = _read_json_object(root / "states.json")
        _require_format_one(states_raw, "states")
        states = frozenset(_string_tuple(states_raw.get("states"), "states"))
        if states != ALLOWED_GAME_STATES:
            raise ValueError("practice pack game states are incomplete")

        graduation = _read_json_object(root / "graduation.json")
        _require_format_one(graduation, "graduation")
        minimum_samples = _integer(graduation.get("minimum_samples"), "minimum_samples")
        required_agreement = _number(
            graduation.get("required_agreement"), "required_agreement"
        )
        if minimum_samples < 300 or not 0.97 <= required_agreement <= 1.0:
            raise ValueError("graduation must require at least 97% of 300 samples")

        vocabulary = _read_json_object(root / "vocabulary.json")
        _require_format_one(vocabulary, "vocabulary")
        target_kinds = set(
            _string_tuple(vocabulary.get("target_kinds"), "target_kinds")
        )
        if not {"light", "fast", "heavy", "ally", "look_marker"}.issubset(
            target_kinds
        ):
            raise ValueError("practice target vocabulary is incomplete")

        return cls(
            root,
            "practice-range",
            truth_hz,
            drills,
            parse_hud_layout(_read_json_object(root / "hud.json")),
            states,
            minimum_samples,
            required_agreement,
        )


@dataclass(frozen=True)
class EvidenceAudit:
    run_directory: Path
    truth_frames: int
    duration_seconds: float
    observed_truth_hz: float
    results: int
    completed_drills: frozenset[str]
    labelled_frames: int


@dataclass(frozen=True)
class PracticeEvidence:
    """Validated, private evidence for one completed or interrupted range run."""

    run_directory: Path
    metadata: RunMetadata
    hud_layout: HudLayout
    truth: tuple[TruthFrame, ...]
    results: tuple[DrillResult, ...]
    frame_paths: tuple[Path, ...]

    @classmethod
    def open(
        cls,
        run_directory: Path | str,
        *,
        role: EvidenceRole,
        pack: PracticePack,
    ) -> "PracticeEvidence":
        require_private_role(role)
        root = _real_directory(Path(run_directory), "practice run")
        metadata = parse_run_metadata(_read_json_object(root / "run.json"))
        if metadata.truth_hz != pack.truth_hz or metadata.drill not in pack.drills:
            raise ValueError("run metadata differs from the practice pack")
        layout = parse_hud_layout(_read_json_object(root / "hud_layout.json"))
        _require_matching_layout(layout, pack.hud_layout)
        truth = tuple(_load_truth(root / "truth.jsonl", pack.states))
        results = tuple(
            _load_results(root / "results.jsonl", metadata.seed, pack.drills)
        )
        frames = _validate_frames(root, truth, metadata.frame_hz)
        return cls(root, metadata, layout, truth, results, frames)

    def audit(
        self,
        *,
        require_all_drills: bool = False,
        hz_tolerance: float = 0.05,
    ) -> EvidenceAudit:
        if not 0 < hz_tolerance < 1:
            raise ValueError("hz_tolerance must be between zero and one")
        if len(self.truth) < 2:
            raise ValueError("at least two truth frames are required")
        timestamps = [frame.timestamp for frame in self.truth]
        for previous, current in zip(timestamps, timestamps[1:]):
            if current < previous:
                raise ValueError("truth timestamps must be monotonic")
            if current - previous > (3 / self.metadata.truth_hz) + 0.002:
                raise ValueError("truth stream has a gap longer than three 30 Hz periods")
        duration = timestamps[-1] - timestamps[0]
        if duration < 1.0:
            raise ValueError("truth cadence needs at least one second of evidence")
        observed_hz = (len(timestamps) - 1) / duration
        if not isclose(
            observed_hz,
            float(self.metadata.truth_hz),
            rel_tol=hz_tolerance,
        ):
            raise ValueError(
                f"truth cadence was {observed_hz:.3f} Hz, expected "
                f"{self.metadata.truth_hz} Hz"
            )
        completed = frozenset(
            result.drill for result in self.results if result.completed
        )
        if not self.results:
            raise ValueError("at least one drill result is required for a run audit")
        if require_all_drills and completed != frozenset(KNOWN_DRILLS):
            missing = sorted(set(KNOWN_DRILLS) - completed)
            raise ValueError(f"completed results are missing drills: {', '.join(missing)}")
        return EvidenceAudit(
            self.run_directory,
            len(self.truth),
            duration,
            observed_hz,
            len(self.results),
            completed,
            len(self.frame_paths),
        )


def parse_run_metadata(raw: dict[str, Any]) -> RunMetadata:
    if raw.get("format_version") != 1:
        raise ValueError("unsupported run metadata format")
    created = raw.get("created_utc")
    if not isinstance(created, str) or not created or len(created) > 80:
        raise ValueError("created_utc must be a bounded timestamp string")
    seed = _int32(raw.get("seed"), "seed")
    drill = raw.get("drill")
    if drill not in KNOWN_DRILLS:
        raise ValueError("run metadata names an unknown drill")
    truth_hz = _integer(raw.get("truth_hz"), "truth_hz")
    frame_hz = _integer(raw.get("frame_hz"), "frame_hz")
    if truth_hz != 30 or not 0 <= frame_hz <= truth_hz:
        raise ValueError("run evidence frequencies are invalid")
    return RunMetadata(1, created, seed, drill, truth_hz, frame_hz)


def parse_hud_layout(raw: dict[str, Any]) -> HudLayout:
    if raw.get("format_version") != 1:
        raise ValueError("unsupported HUD layout format")
    if raw.get("coordinate_space") != "normalized_top_left":
        raise ValueError("HUD layout must use normalized top-left coordinates")
    regions_raw = _object(raw.get("regions"), "HUD regions")
    if set(regions_raw) != REQUIRED_HUD_REGIONS:
        raise ValueError("HUD layout region set is incomplete or unexpected")
    regions: dict[str, Box] = {}
    for name, values in regions_raw.items():
        if not isinstance(values, list) or len(values) != 4:
            raise ValueError(f"HUD region {name} must contain four numbers")
        box = Box(*(_number(value, f"HUD region {name}") for value in values))
        if (
            box.x < 0
            or box.y < 0
            or box.x + box.width > 1
            or box.y + box.height > 1
        ):
            raise ValueError(f"HUD region {name} leaves normalized screen bounds")
        regions[name] = box
    return HudLayout(1, "normalized_top_left", regions)


def _load_truth(path: Path, states: frozenset[str]) -> Iterable[TruthFrame]:
    count = 0
    for line in _json_lines(path, MAX_TRUTH_LINE_BYTES):
        count += 1
        if count > MAX_TRUTH_FRAMES:
            raise ValueError("truth.jsonl has too many frames")
        frame = parse_truth_line(line)
        if frame.game_state not in states:
            raise ValueError("truth frame state is not declared by the practice pack")
        yield frame
    if count == 0:
        raise ValueError("truth.jsonl is empty")


def _load_results(
    path: Path, seed: int, drills: tuple[str, ...]
) -> Iterable[DrillResult]:
    count = 0
    for line in _json_lines(path, MAX_RESULT_LINE_BYTES):
        count += 1
        if count > MAX_RESULTS:
            raise ValueError("results.jsonl has too many records")
        try:
            raw = json.loads(line)
        except (UnicodeDecodeError, json.JSONDecodeError) as error:
            raise ValueError(f"invalid result JSON: {error}") from error
        raw = _object(raw, "drill result")
        drill = raw.get("drill")
        if drill not in drills:
            raise ValueError("result names an unknown drill")
        result_seed = _int32(raw.get("seed"), "result seed")
        if result_seed != seed:
            raise ValueError("result seed differs from its run")
        completed = raw.get("completed")
        if not isinstance(completed, bool):
            raise ValueError("completed must be boolean")
        time_seconds = _number(raw.get("time"), "result time")
        shots = _nonnegative_integer(raw.get("shots"), "shots")
        hits = _nonnegative_integer(raw.get("hits"), "hits")
        friendly_hits = _nonnegative_integer(raw.get("friendly_hits"), "friendly_hits")
        times_down = _nonnegative_integer(raw.get("times_down"), "times_down")
        accuracy = _number(raw.get("accuracy"), "accuracy")
        if time_seconds < 0 or hits > shots or not 0 <= accuracy <= 1:
            raise ValueError("result counts, duration, or accuracy are inconsistent")
        expected_accuracy = hits / shots if shots else 0.0
        if not isclose(accuracy, expected_accuracy, abs_tol=0.0006):
            raise ValueError("result accuracy differs from hits divided by shots")
        yield DrillResult(
            drill,
            result_seed,
            completed,
            time_seconds,
            shots,
            hits,
            accuracy,
            friendly_hits,
            times_down,
        )


def _validate_frames(
    root: Path, truth: tuple[TruthFrame, ...], frame_hz: int
) -> tuple[Path, ...]:
    names = [frame.screenshot for frame in truth if frame.screenshot is not None]
    if len(names) != len(set(names)):
        raise ValueError("a labelled screenshot is referenced more than once")
    frames_directory = root / "frames"
    if frame_hz == 0:
        if names:
            raise ValueError("truth references screenshots while frame capture is disabled")
        if frames_directory.is_symlink():
            raise ValueError("frames must not be a symbolic link")
        if frames_directory.exists():
            if not frames_directory.is_dir() or any(frames_directory.iterdir()):
                raise ValueError("frame capture is disabled but the frames path is not empty")
        return ()
    if not names:
        raise ValueError("frame capture is enabled but no truth frame labels a screenshot")
    directory = _real_directory(frames_directory, "frames")
    disk_names = set()
    paths = []
    for entry in directory.iterdir():
        if entry.is_symlink() or not entry.is_file():
            raise ValueError("frames must contain regular files only")
        disk_names.add(entry.name)
    if disk_names != set(names):
        missing = sorted(set(names) - disk_names)
        orphaned = sorted(disk_names - set(names))
        raise ValueError(
            "labelled frames differ from disk; "
            f"missing={missing}, orphaned={orphaned}"
        )
    for name in names:
        if not (
            len(name) == len("frame-00000000.png")
            and name.startswith("frame-")
            and name.endswith(".png")
            and name[6:14].isdigit()
        ):
            raise ValueError(f"labelled frame has an unexpected name: {name}")
        path = directory / name
        size = path.stat().st_size
        if size < len(PNG_SIGNATURE) or size > MAX_FRAME_BYTES:
            raise ValueError(f"labelled frame {name} has an invalid size")
        _validate_png_header(path, name)
        paths.append(path)
    return tuple(paths)


def _require_matching_layout(actual: HudLayout, expected: HudLayout) -> None:
    if (
        actual.coordinate_space != expected.coordinate_space
        or actual.regions != expected.regions
    ):
        raise ValueError("run HUD layout differs from the practice pack")


def _validate_png_header(path: Path, name: str) -> None:
    with path.open("rb") as stream:
        header = stream.read(24)
    if (
        len(header) != 24
        or header[:8] != PNG_SIGNATURE
        or int.from_bytes(header[8:12], "big") != 13
        or header[12:16] != b"IHDR"
        or int.from_bytes(header[16:20], "big") == 0
        or int.from_bytes(header[20:24], "big") == 0
    ):
        raise ValueError(f"labelled frame {name} has an invalid PNG header")


def _json_lines(path: Path, maximum_line_bytes: int) -> Iterable[bytes]:
    _regular_file(path, "evidence JSONL")
    with path.open("rb") as stream:
        while True:
            line = stream.readline(maximum_line_bytes + 1)
            if not line:
                return
            if len(line) > maximum_line_bytes:
                raise ValueError(f"{path.name} line exceeds its size limit")
            if not line.endswith(b"\n"):
                raise ValueError(f"{path.name} must end every record with a newline")
            if not line.strip():
                raise ValueError(f"{path.name} contains a blank record")
            yield line


def _read_json_object(path: Path) -> dict[str, Any]:
    _regular_file(path, "JSON metadata")
    if path.stat().st_size > MAX_METADATA_BYTES:
        raise ValueError(f"{path.name} exceeds its size limit")
    try:
        raw = json.loads(path.read_bytes())
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise ValueError(f"invalid JSON in {path.name}: {error}") from error
    return _object(raw, path.name)


def _real_directory(path: Path, label: str) -> Path:
    if path.is_symlink() or not path.is_dir():
        raise ValueError(f"{label} must be a real directory")
    return path.resolve()


def _regular_file(path: Path, label: str) -> None:
    if path.is_symlink() or not path.is_file():
        raise ValueError(f"{label} must be a regular file: {path.name}")


def _object(raw: Any, name: str) -> dict[str, Any]:
    if not isinstance(raw, dict):
        raise ValueError(f"{name} must be an object")
    return raw


def _require_format_one(raw: dict[str, Any], name: str) -> None:
    if raw.get("format_version") != 1:
        raise ValueError(f"unsupported {name} format")


def _string_tuple(raw: Any, name: str) -> tuple[str, ...]:
    if not isinstance(raw, list) or not all(
        isinstance(value, str) and value for value in raw
    ):
        raise ValueError(f"{name} must be a list of non-empty strings")
    return tuple(raw)


def _integer(raw: Any, name: str) -> int:
    if isinstance(raw, bool) or not isinstance(raw, int):
        raise ValueError(f"{name} must be an integer")
    return raw


def _nonnegative_integer(raw: Any, name: str) -> int:
    value = _integer(raw, name)
    if value < 0:
        raise ValueError(f"{name} must be non-negative")
    return value


def _int32(raw: Any, name: str) -> int:
    value = _integer(raw, name)
    if not -(2**31) <= value < 2**31:
        raise ValueError(f"{name} must fit a signed 32-bit integer")
    return value


def _number(raw: Any, name: str) -> float:
    if (
        isinstance(raw, bool)
        or not isinstance(raw, (int, float))
        or not isfinite(float(raw))
    ):
        raise ValueError(f"{name} must be a finite number")
    return float(raw)
