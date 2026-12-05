import unittest

from athena.training.takeover import Driver, TakeoverController
from athena.training.video_import import TimelineEvent, choose_frame_times, group_encounters, supported_video


class TrainingTests(unittest.TestCase):
    def test_human_input_takes_over_immediately(self):
        controller = TakeoverController()
        self.assertEqual(controller.update(1.0, human_active=True, agent_input_allowed=True), Driver.HUMAN)

    def test_takeover_records_lead_up(self):
        controller = TakeoverController(lead_up_seconds=5)
        controller.record_agent_action(1.0, {"action": "advance"})
        controller.record_agent_action(7.0, {"action": "fire"})
        controller.update(7.1, human_active=True, agent_input_allowed=True)
        self.assertEqual([sample.action["action"] for sample in controller.events[0].lead_up], ["fire"])

    def test_agent_resumes_only_after_quiet_period(self):
        controller = TakeoverController(quiet_seconds=0.75)
        controller.update(1.0, human_active=True, agent_input_allowed=True)
        self.assertEqual(controller.update(1.7, human_active=False, agent_input_allowed=True), Driver.HUMAN)
        self.assertEqual(controller.update(1.75, human_active=False, agent_input_allowed=True), Driver.AGENT)

    def test_focus_loss_releases_and_requires_explicit_rearm(self):
        controller = TakeoverController()
        self.assertEqual(controller.update(1.0, human_active=False, agent_input_allowed=False), Driver.RELEASED)
        self.assertEqual(controller.update(2.0, human_active=False, agent_input_allowed=True), Driver.RELEASED)
        self.assertEqual(controller.arm_agent(human_active=False, agent_input_allowed=True), Driver.AGENT)

    def test_encounters_split_on_large_gap(self):
        events = [TimelineEvent(1, "enemy", "one", 0.9), TimelineEvent(4, "shot", "two", 0.9), TimelineEvent(30, "enemy", "three", 0.9)]
        self.assertEqual(len(group_encounters(events)), 2)

    def test_frame_budget_is_bounded(self):
        events = [TimelineEvent(float(index), "frame", str(index), 1.0) for index in range(20)]
        chosen = choose_frame_times(events, budget=5)
        self.assertEqual((len(chosen), chosen[0], chosen[-1]), (5, 0, 19))

    def test_supported_aspect_ratio(self):
        self.assertTrue(supported_video(1920, 1080, [(16, 9)]))
        self.assertFalse(supported_video(1000, 1000, [(16, 9)]))


if __name__ == "__main__":
    unittest.main()
