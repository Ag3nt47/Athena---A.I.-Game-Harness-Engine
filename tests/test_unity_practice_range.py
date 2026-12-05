import re
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "practice-range" / "Assets" / "PracticeRange" / "Scripts"


class UnityPracticeRangeTests(unittest.TestCase):
    def setUp(self):
        self.files = sorted(SCRIPTS.glob("*.cs"))
        self.sources = {path.name: path.read_text(encoding="utf-8") for path in self.files}
        self.all_source = "\n".join(self.sources.values())

    def test_reconstructs_exact_thirteen_script_package(self):
        self.assertEqual(
            [path.name for path in self.files],
            sorted(
                [
                    "CommandLineOptions.cs",
                    "DrillDirector.cs",
                    "EvidenceWriter.cs",
                    "PickupActor.cs",
                    "PracticeRangeApp.cs",
                    "RangeBuilder.cs",
                    "RangeHud.cs",
                    "RangePlayer.cs",
                    "RangeWeapon.cs",
                    "SwitchDoor.cs",
                    "TargetActor.cs",
                    "TruthRecorder.cs",
                    "WaypointCourse.cs",
                ]
            ),
        )

    def test_all_ten_drills_have_stable_f_key_order_and_builders(self):
        director = self.sources["DrillDirector.cs"]
        names_match = re.search(r"DrillNames\s*=\s*\{(?P<body>.*?)\};", director, re.S)
        self.assertIsNotNone(names_match)
        names = re.findall(r'"([a-z_]+)"', names_match.group("body"))
        self.assertEqual(
            names,
            [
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
            ],
        )
        app = self.sources["PracticeRangeApp.cs"]
        for number in range(1, 11):
            self.assertIn(f"keyboard.f{number}Key", app)
        for name in names:
            self.assertRegex(director, rf'case "{name}"\s*:')

    def test_documented_player_arguments_are_parsed(self):
        source = self.sources["CommandLineOptions.cs"]
        for argument in ["-drill", "-auto", "-seed", "-frames", "-randomize"]:
            self.assertIn(f'case "{argument}"', source)
        self.assertNotIn("DateTime.UtcNow.Ticks", source)
        builder = self.sources["RangeBuilder.cs"]
        self.assertGreaterEqual(builder.count("new System.Random(app.Options.Seed)"), 2)
        self.assertIn("StableSalt", builder)
        self.assertNotIn("GetHashCode", self.all_source)
        self.assertNotIn("UnityEngine.Random", self.all_source)

    def test_shape_and_colour_semantics_are_redundant(self):
        director = self.sources["DrillDirector.cs"]
        expected = {
            "light": "PrimitiveType.Cube",
            "fast": "PrimitiveType.Sphere",
            "heavy": "PrimitiveType.Capsule",
            "ally": "PrimitiveType.Cylinder",
            "look_marker": "PrimitiveType.Sphere",
        }
        for kind, primitive in expected.items():
            self.assertIn(f'kind == "{kind}"', director)
            self.assertIn(primitive, director)
        for kind in ["rifle", "launcher", "ammo", "switch", "waypoint"]:
            self.assertIn(f'"{kind}"', self.all_source)

    def test_staged_states_gate_all_player_input(self):
        director = self.sources["DrillDirector.cs"]
        for state in ["Loading", "Cutscene", "Play", "Menu", "Down", "MissionEnd"]:
            self.assertIn(state, director)
        self.assertIn("State == RangeState.Play", director)
        player = self.sources["RangePlayer.cs"]
        weapon = self.sources["RangeWeapon.cs"]
        self.assertIn("!app.Director.InputAllowed", player)
        self.assertIn("!app.Director.InputAllowed", weapon)

    def test_answer_key_outputs_and_schema_are_present(self):
        writer = self.sources["EvidenceWriter.cs"]
        truth = self.sources["TruthRecorder.cs"]
        director = self.sources["DrillDirector.cs"]
        for output in ["truth.jsonl", "results.jsonl", "hud_layout.json", '"frames"']:
            self.assertIn(output, writer)
        self.assertIn("1f / 30f", truth)
        for field in [
            "timestamp",
            "game_state",
            "player_position",
            "facing_deg",
            "shields",
            "ammo",
            "objects",
            "distance_m",
            "screen_box",
            "screenshot",
        ]:
            self.assertIn(f'\\"{field}\\"', truth)
        for field in ["completed", "time", "shots", "hits", "accuracy", "friendly_hits", "times_down"]:
            self.assertIn(f'\\"{field}\\"', director)

    def test_truth_transport_is_loopback_only_and_agent_path_is_isolated(self):
        writer = self.sources["EvidenceWriter.cs"]
        self.assertIn("IPAddress.Loopback", writer)
        for forbidden in ["HttpClient", "WebRequest", "Process.Start", "DllImport", "UnityEditor"]:
            self.assertNotIn(forbidden, self.all_source)
        for player_file in ["RangePlayer.cs", "RangeWeapon.cs"]:
            self.assertNotIn("TruthRecorder", self.sources[player_file])
            self.assertNotIn("EvidenceWriter", self.sources[player_file])

    def test_friend_or_foe_requires_zero_friendly_hits(self):
        director = self.sources["DrillDirector.cs"]
        self.assertIn('currentDrill == "friend_or_foe"', director)
        self.assertIn("Finish(friendlyHits == 0)", director)

    def test_pickup_drill_requires_actions_in_order_and_waypoints_advance(self):
        director = self.sources["DrillDirector.cs"]
        waypoints = self.sources["WaypointCourse.cs"]
        self.assertIn('action == "reload" && riflePicked', director)
        self.assertIn('action == "swap" && riflePicked && reloaded', director)
        self.assertIn("owner.gates[owner.current]", waypoints)
        self.assertIn("nextGate.gameObject.SetActive(true)", waypoints)

    def test_project_pins_unity_six_and_input_system(self):
        project_version = (ROOT / "practice-range" / "ProjectSettings" / "ProjectVersion.txt").read_text()
        project_settings = (ROOT / "practice-range" / "ProjectSettings" / "ProjectSettings.asset").read_text()
        manifest = (ROOT / "practice-range" / "Packages" / "manifest.json").read_text()
        self.assertIn("6000.3.19f1", project_version)
        self.assertIn("activeInputHandler: 1", project_settings)
        self.assertIn("runInBackground: 1", project_settings)
        self.assertIn('"com.unity.inputsystem"', manifest)
        self.assertIn('"com.unity.ugui"', manifest)

    def test_bootstrap_scene_is_enabled_and_batch_build_is_explicit(self):
        project = ROOT / "practice-range"
        scene_path = project / "Assets" / "PracticeRange" / "Scenes" / "Bootstrap.unity"
        scene_meta = scene_path.with_suffix(".unity.meta")
        build_settings = (project / "ProjectSettings" / "EditorBuildSettings.asset").read_text()
        build_script = (project / "Assets" / "Editor" / "BuildRange.cs").read_text()

        self.assertTrue(scene_path.is_file())
        self.assertIn("guid: 54f27410b59b44bc93d9ae731ad36641", scene_meta.read_text())
        self.assertIn("enabled: 1", build_settings)
        self.assertIn("Assets/PracticeRange/Scenes/Bootstrap.unity", build_settings)
        self.assertIn("54f27410b59b44bc93d9ae731ad36641", build_settings)
        self.assertIn("public static void Build()", build_script)
        self.assertIn('ReadRequiredOption("-buildOutput")', build_script)
        self.assertIn("BuildTarget.StandaloneWindows64", build_script)
        self.assertIn("report.summary.result != BuildResult.Succeeded", build_script)


if __name__ == "__main__":
    unittest.main()
