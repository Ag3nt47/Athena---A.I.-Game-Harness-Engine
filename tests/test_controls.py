import unittest

from athena.core.controls import (
    Binding,
    BindingSource,
    ControlProfile,
    DeviceFamily,
    LookCalibration,
    average_look_response,
    detect_device_from_prompt,
)


class ControlTests(unittest.TestCase):
    def test_detects_xbox_prompt(self):
        self.assertEqual(detect_device_from_prompt("Hold Button X to pick up"), DeviceFamily.XBOX)

    def test_detects_playstation_prompt(self):
        self.assertEqual(detect_device_from_prompt("Press Cross"), DeviceFamily.PLAYSTATION)

    def test_detects_keyboard_prompt(self):
        self.assertEqual(detect_device_from_prompt("Press Enter"), DeviceFamily.KEYBOARD_MOUSE)

    def test_profile_is_not_ready_until_every_binding_verified(self):
        profile = ControlProfile(DeviceFamily.XBOX, ["fire", "jump"])
        profile.bind(Binding("fire", "RT", BindingSource.SETTINGS, True))
        profile.bind(Binding("jump", "A", BindingSource.PROMPT))
        self.assertEqual(profile.missing, ("jump",))
        profile.verify("jump")
        self.assertTrue(profile.ready)

    def test_rejects_invalid_action_name(self):
        with self.assertRaises(ValueError):
            ControlProfile(DeviceFamily.XBOX, ["../../fire"])

    def test_average_look_response(self):
        value = average_look_response([LookCalibration(0.5, 100, 1), LookCalibration(1, 300, 1)])
        self.assertEqual(value, 250)


if __name__ == "__main__":
    unittest.main()
