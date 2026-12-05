import unittest

from athena.hud.tactical.solution import lead_degrees, range_from_height, shots_to_kill, threat_score, time_to_kill_seconds


class TacticalTests(unittest.TestCase):
    def test_range_is_positive_and_sourced(self):
        result = range_from_height(box_height_px=92, screen_height_px=720, vertical_fov_deg=60, real_height_m=2.4)
        self.assertGreater(result.value, 0)
        self.assertEqual(result.source, "apparent_height")

    def test_stationary_target_needs_no_lead(self):
        self.assertEqual(lead_degrees(range_m=20, projectile_speed_m_s=80, target_lateral_speed_m_s=0).value, 0)

    def test_shots_round_up(self):
        self.assertEqual(shots_to_kill(target_effective_health=101, damage_per_shot=25), 5)

    def test_time_between_first_and_last_shot(self):
        self.assertEqual(time_to_kill_seconds(shots=4, rounds_per_second=3).value, 1)

    def test_firing_target_is_more_threatening(self):
        quiet = threat_score(type_weight=10, range_m=20, facing_weight=1, firing=False)
        firing = threat_score(type_weight=10, range_m=20, facing_weight=1, firing=True)
        self.assertGreater(firing.value, quiet.value)

    def test_invalid_range_rejected(self):
        with self.assertRaises(ValueError):
            range_from_height(box_height_px=0, screen_height_px=720, vertical_fov_deg=60, real_height_m=2)


if __name__ == "__main__":
    unittest.main()
