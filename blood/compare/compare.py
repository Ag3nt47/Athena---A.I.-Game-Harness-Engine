"""Run the same random cases through the Python package and the Blood port.

    cd blood
    blood build compare.main -o athena-compare
    python3 compare/compare.py ./athena-compare

Results must agree exactly, except range and lead-angle values, which may
differ by a few units in the last place: Blood has its own tan and atan2.
Exits 0 when the two versions agree, 1 when they do not.
"""

from __future__ import annotations

import random
import struct
import subprocess
import sys
import tempfile
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

from athena.core.game_state import GameStateDetector  # noqa: E402
from athena.hud.tactical.solution import lead_degrees, range_from_height, shots_to_kill, threat_score  # noqa: E402
from athena.practice.grading import Box, intersection_over_union  # noqa: E402
from athena.training.video_import import TimelineEvent, choose_frame_times, group_encounters  # noqa: E402

SEED = 47
TRIG_TOLERANCE_ULPS = 4
PHASES = ["play", "cutscene", "loading", "menu", "down", "mission_end", "uncertain", "banana"]


def bits(value: float) -> int:
    return struct.unpack("<Q", struct.pack("<d", float(value)))[0]


def build_cases() -> tuple[list[str], list[str]]:
    rnd = random.Random(SEED)
    cases: list[str] = []
    expected: list[str] = []

    detector = GameStateDetector()
    now = 0.0
    for _ in range(20000):
        now += rnd.choice([0.0, 0.01, 0.05, 0.1, 0.2, 0.26, 0.5, rnd.random()])
        chosen = rnd.sample(PHASES, rnd.choice([0, 1, 1, 1, 2, 2, 3]))
        clues = {name: rnd.choice([rnd.random(), rnd.random(), 0.9, 0.95, 0.8, 0.78, 1.5, -0.2, 0.6, 0.68]) for name in chosen}
        cases.append("D|%r|%s" % (now, ",".join("%s:%r" % item for item in clues.items())))
        state = detector.update(now, clues)
        expected.append("D %s %d %d" % (state.phase.value, bits(state.confidence), bits(state.since)))

    def number() -> float:
        return rnd.choice([rnd.uniform(0.01, 2000), rnd.uniform(0.01, 200), 0.0, -1.0, 1.0, 25.0, 100.0])

    for _ in range(5000):
        a = [number() for _ in range(4)]
        cases.append("R|" + "|".join(map(repr, a)))
        try:
            estimate = range_from_height(box_height_px=a[0], screen_height_px=a[1], vertical_fov_deg=a[2], real_height_m=a[3])
            expected.append("R %d %d" % (bits(estimate.value), bits(estimate.confidence)))
        except ValueError:
            expected.append("R invalid")

        a = [number(), number(), rnd.uniform(-50, 50)]
        cases.append("L|" + "|".join(map(repr, a)))
        try:
            expected.append("L %d" % bits(lead_degrees(range_m=a[0], projectile_speed_m_s=a[1], target_lateral_speed_m_s=a[2]).value))
        except ValueError:
            expected.append("L invalid")

        a = [number(), number(), rnd.uniform(-1, 3)]
        firing = rnd.random() < 0.5
        cases.append("T|" + "|".join(map(repr, a)) + "|" + ("1" if firing else "0"))
        try:
            expected.append("T %d" % bits(threat_score(type_weight=a[0], range_m=a[1], facing_weight=a[2], firing=firing).value))
        except ValueError:
            expected.append("T invalid")

        a = [number(), number()]
        cases.append("S|" + "|".join(map(repr, a)))
        try:
            expected.append("S %d" % shots_to_kill(target_effective_health=a[0], damage_per_shot=a[1]))
        except ValueError:
            expected.append("S invalid")

        a = [rnd.uniform(0, 300), rnd.uniform(0, 300), rnd.uniform(0.5, 150), rnd.uniform(0.5, 150)]
        b = [rnd.uniform(0, 300), rnd.uniform(0, 300), rnd.uniform(0.5, 150), rnd.uniform(0.5, 150)]
        cases.append("I|" + "|".join(map(repr, a + b)))
        expected.append("I %d" % bits(intersection_over_union(Box(*a), Box(*b))))

    for _ in range(3000):
        budget = rnd.randint(1, 40)
        times = [rnd.choice([float(rnd.randint(0, 200)), rnd.uniform(0, 200)]) for _ in range(rnd.randint(1, 60))]
        cases.append("F|%d|%s" % (budget, ",".join(map(repr, times))))
        events = [TimelineEvent(time, "frame", "", 1.0) for time in times]
        expected.append("F" + "".join(" %d" % bits(time) for time in choose_frame_times(events, budget=budget)))
        expected.append("G" + "".join(" %d" % len(group) for group in group_encounters(events)))

    return cases, expected


def close_enough(want: str, got: str) -> bool:
    """Range and lead values may differ in the last place; nothing else may."""
    if want == got:
        return True
    left, right = want.split(), got.split()
    if left[0] not in {"R", "L"} or left[0] != right[0] or len(left) != len(right) or "invalid" in left + right:
        return False
    return all(abs(int(a) - int(b)) <= TRIG_TOLERANCE_ULPS for a, b in zip(left[1:], right[1:]))


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print(__doc__)
        return 2
    cases, expected = build_cases()
    with tempfile.TemporaryDirectory() as folder:
        case_file = Path(folder) / "cases.txt"
        case_file.write_text("\n".join(cases) + "\n", encoding="utf-8")
        actual = subprocess.run([argv[1], str(case_file)], check=True, capture_output=True, text=True).stdout.splitlines()
    if len(actual) != len(expected):
        print(f"MISMATCH: Python produced {len(expected)} results, Blood produced {len(actual)}")
        return 1
    last_place = Counter(want[0] for want, got in zip(expected, actual) if want != got and close_enough(want, got))
    wrong = [(index, want, got) for index, (want, got) in enumerate(zip(expected, actual)) if not close_enough(want, got)]
    print(f"{len(cases)} cases, {len(expected)} results compared")
    print(f"identical: {len(expected) - sum(last_place.values()) - len(wrong)}")
    print(f"range and lead values differing in the last place only: {sum(last_place.values())}")
    for index, want, got in wrong[:10]:
        print(f"MISMATCH at result {index}: Python {want!r}, Blood {got!r}")
    print("MISMATCH" if wrong else "OK")
    return 1 if wrong else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
