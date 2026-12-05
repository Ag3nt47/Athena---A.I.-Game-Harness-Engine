import unittest

from athena.interface.orders import resolve, validate_order


VOCABULARY = {
    "stance": {"advance", "fall_back", "hold"},
    "priority_target": {"heavy", "light"},
    "weapon_pref": {"energy_sidearm", "rifle"},
}


def payload():
    return {
        "t": 100.0,
        "ttl_s": 4.0,
        "default": {"stance": "advance", "priority_target": "heavy"},
        "rules": [
            {"when": {"shield_pct": {"lt": 40}}, "then": {"stance": "fall_back"}},
            {"when": {"contacts": {"eq": 0}}, "then": {"stance": "advance", "priority_target": None}},
        ],
        "reason": "Strip shields, then push.",
    }


class OrderTests(unittest.TestCase):
    def test_valid_order_uses_matching_rule(self):
        order = validate_order(payload(), VOCABULARY)
        decision = resolve(order, now=102, state={"shield_pct": 22}, fallback={"stance": "hold"})
        self.assertEqual(decision.action["stance"], "fall_back")

    def test_default_when_no_rule_matches(self):
        order = validate_order(payload(), VOCABULARY)
        self.assertEqual(resolve(order, now=102, state={"shield_pct": 80, "contacts": 2}, fallback={"stance": "hold"}).source, "default")

    def test_expired_order_falls_back(self):
        order = validate_order(payload(), VOCABULARY)
        self.assertEqual(resolve(order, now=105, state={}, fallback={"stance": "hold"}).source, "fallback")

    def test_veto_wins(self):
        order = validate_order(payload(), VOCABULARY)
        decision = resolve(order, now=101, state={}, fallback={"stance": "hold"}, veto="focus_lost")
        self.assertEqual((decision.source, decision.veto), ("veto", "focus_lost"))

    def test_rejects_unknown_vocabulary(self):
        raw = payload()
        raw["default"]["stance"] = "speedrun"
        with self.assertRaises(ValueError):
            validate_order(raw, VOCABULARY)

    def test_rejects_long_ttl(self):
        raw = payload()
        raw["ttl_s"] = 7
        with self.assertRaises(ValueError):
            validate_order(raw, VOCABULARY)

    def test_rejects_unknown_fields(self):
        raw = payload()
        raw["shell"] = "calc.exe"
        with self.assertRaises(ValueError):
            validate_order(raw, VOCABULARY)


if __name__ == "__main__":
    unittest.main()
