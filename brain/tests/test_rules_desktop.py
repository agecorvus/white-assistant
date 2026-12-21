"""Desktop app rules: the right phrases match and the others do not slip in."""

import unittest

from white.rules.desktop import RULES


def _rule(name):
    return next(r for r in RULES if r.name == name)


class TestDesktopRules(unittest.TestCase):
    def test_window_matches(self):
        r = _rule("window").pattern
        for text in ("open the 3d workshop", "open the workshop", "open tasks", "show me the log",
                     "open settings on the other monitor"):
            self.assertTrue(r.match(text), text)

    def test_window_leaves_other_commands_alone(self):
        r = _rule("window").pattern
        for text in ("open the door", "open the camera", "play some music"):
            self.assertIsNone(r.match(text), text)

    def test_app_extracts_the_name(self):
        m = _rule("window_app").pattern.match("open the app calculator")
        self.assertEqual(m["x"], "calculator")

    def test_mood(self):
        r = _rule("mood").pattern
        self.assertTrue(r.match("fine thanks and you"))
        self.assertTrue(r.match("terrible"))
        self.assertIsNone(r.match("fine, turn on the light"))


if __name__ == "__main__":
    unittest.main()
