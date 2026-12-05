import unittest

from athena.core.game_state import GamePhase, GameStateDetector


class GameStateTests(unittest.TestCase):
    def test_play_requires_hold(self):
        detector = GameStateDetector()
        self.assertFalse(detector.update(1.0, {"play": 0.9}).input_allowed)
        self.assertTrue(detector.update(1.21, {"play": 0.9}).input_allowed)

    def test_non_play_candidate_revokes_input_immediately(self):
        detector = GameStateDetector()
        detector.update(1.0, {"play": 0.9})
        detector.update(1.3, {"play": 0.9})
        self.assertEqual(detector.update(2.0, {"cutscene": 0.95}).phase, GamePhase.UNCERTAIN)

    def test_cutscene_needs_half_second(self):
        detector = GameStateDetector()
        detector.update(3.0, {"cutscene": 0.9})
        self.assertEqual(detector.update(3.49, {"cutscene": 0.9}).phase, GamePhase.UNCERTAIN)
        self.assertEqual(detector.update(3.5, {"cutscene": 0.9}).phase, GamePhase.CUTSCENE)

    def test_ambiguous_clues_fail_closed(self):
        detector = GameStateDetector()
        self.assertEqual(detector.update(1.0, {"play": 0.8, "menu": 0.78}).phase, GamePhase.UNCERTAIN)

    def test_unknown_clues_are_ignored(self):
        detector = GameStateDetector()
        self.assertEqual(detector.update(1.0, {"banana": 1.0}).phase, GamePhase.UNCERTAIN)


if __name__ == "__main__":
    unittest.main()
