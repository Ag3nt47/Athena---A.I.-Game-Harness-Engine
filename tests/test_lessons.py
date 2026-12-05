import unittest

from athena.memory.lessons import Lesson, LessonStatus


def lesson(human_directed=False):
    return Lesson(
        id="halo-ce-0007",
        text="Break line of sight when shields are low.",
        tags=("low_shield", "under_fire"),
        kit="shooter",
        learned_in="halo-ce",
        origin="demonstration",
        fast={"when": {"shield_pct": {"lt": 30}}, "then": {"stance": "fall_back"}},
        human_directed=human_directed,
    )


class LessonTests(unittest.TestCase):
    def test_three_of_four_successes_is_proven(self):
        value = lesson()
        for success in (True, True, True, False):
            status = value.record("halo-ce", success=success)
        self.assertEqual(status, LessonStatus.PROVEN)

    def test_one_of_four_successes_is_failed(self):
        value = lesson()
        for success in (True, False, False, False):
            status = value.record("halo-ce", success=success)
        self.assertEqual(status, LessonStatus.FAILED)

    def test_one_success_is_still_candidate(self):
        self.assertEqual(lesson().record("halo-ce", success=True), LessonStatus.CANDIDATE)

    def test_human_direction_is_trusted_in_source_game(self):
        self.assertEqual(lesson(True).status_in("halo-ce"), LessonStatus.PROVEN)

    def test_two_proven_games_make_genre_lesson(self):
        value = lesson()
        for game in ("halo-ce", "other-shooter"):
            for _ in range(3):
                value.record(game, success=True)
        self.assertTrue(value.genre_proven)

    def test_fast_rule_requires_evidence(self):
        with self.assertRaises(ValueError):
            lesson().compile_fast("halo-ce")


if __name__ == "__main__":
    unittest.main()
