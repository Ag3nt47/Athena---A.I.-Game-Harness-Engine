import json
import unittest

from athena.practice.grading import Box, Graduation, intersection_over_union
from athena.practice.truth_listener import MAX_TRUTH_LINE_BYTES, parse_truth_line


def truth():
    return {
        "timestamp": 1.5,
        "game_state": "play",
        "player_position": [1, 2, 3],
        "facing_deg": 90,
        "shields": 75,
        "ammo": 24,
        "objects": [{"id": "enemy-1", "kind": "heavy", "distance_m": 12, "screen_box": [10, 20, 30, 40]}],
        "screenshot": "frame-0001.png",
    }


class PracticeTests(unittest.TestCase):
    def test_iou_identical(self):
        self.assertEqual(intersection_over_union(Box(0, 0, 10, 10), Box(0, 0, 10, 10)), 1)

    def test_iou_disjoint(self):
        self.assertEqual(intersection_over_union(Box(0, 0, 10, 10), Box(20, 20, 10, 10)), 0)

    def test_graduates_at_97_percent_of_300(self):
        grade = Graduation()
        for index in range(300):
            grade.add(index < 291)
        self.assertTrue(grade.graduated)

    def test_does_not_graduate_early(self):
        grade = Graduation()
        for _ in range(299):
            grade.add(True)
        self.assertFalse(grade.graduated)

    def test_numeric_tolerance(self):
        self.assertTrue(Graduation().add_numeric(10.2, 10.0, 0.25))

    def test_truth_line_parses(self):
        frame = parse_truth_line(json.dumps(truth()))
        self.assertEqual((frame.game_state, frame.objects[0].kind), ("play", "heavy"))

    def test_truth_line_rejects_bad_state(self):
        raw = truth()
        raw["game_state"] = "multiplayer"
        with self.assertRaises(ValueError):
            parse_truth_line(json.dumps(raw))

    def test_truth_line_has_size_limit(self):
        with self.assertRaises(ValueError):
            parse_truth_line(b" " * (MAX_TRUTH_LINE_BYTES + 1))

    def test_truth_line_rejects_screenshot_path(self):
        raw = truth()
        raw["screenshot"] = "../private/frame.png"
        with self.assertRaises(ValueError):
            parse_truth_line(json.dumps(raw))

    def test_truth_line_rejects_impossible_geometry(self):
        raw = truth()
        raw["objects"][0]["screen_box"] = [10, 20, -1, 40]
        with self.assertRaises(ValueError):
            parse_truth_line(json.dumps(raw))

        raw = truth()
        raw["objects"][0]["distance_m"] = -1
        with self.assertRaises(ValueError):
            parse_truth_line(json.dumps(raw))

    def test_truth_line_rejects_boolean_numbers(self):
        raw = truth()
        raw["ammo"] = True
        with self.assertRaises(ValueError):
            parse_truth_line(json.dumps(raw))



if __name__ == "__main__":
    unittest.main()
