import os
import tempfile
import unittest

from _load import load

m = load("ac-power-sync")

MODES = [
    ("2880x1800@120.001", 2880, 1800, 120.001, 2.0, [], {"is-current": True}),
    ("2880x1800@60.001", 2880, 1800, 60.001, 2.0, [], {}),
    ("2560x1600@59.987", 2560, 1600, 59.987, 2.0, [], {}),
]
EXT = [("1920x1080@60", 1920, 1080, 60.0, 1.0, [], {"is-current": True})]
STATE = (
    7,
    [(("eDP-1", "SDC", "x", "0"), MODES, {"is-builtin": True}),
     (("HDMI-1", "A", "b", "c"), EXT, {"color-mode": 0})],
    [(0, 0, 2.0, 0, True, [("eDP-1", "SDC", "x", "0")], {}),
     (1440, 0, 1.0, 0, False, [("HDMI-1", "A", "b", "c")], {})],
    {"layout-mode": 2, "supports-changing-layout-mode": True},
)


class PickMode(unittest.TestCase):
    def test_nearest_rate_same_resolution(self):
        self.assertEqual(m.pick_mode(MODES, 2880, 1800, 60), "2880x1800@60.001")
        self.assertEqual(m.pick_mode(MODES, 2880, 1800, 120), "2880x1800@120.001")

    def test_no_mode_at_resolution(self):
        self.assertIsNone(m.pick_mode(MODES, 100, 100, 60))


class BuildConfig(unittest.TestCase):
    def test_changes_only_builtin_and_keeps_options(self):
        serial, lm, props = m.build_config(STATE, 60)
        self.assertEqual(serial, 7)
        self.assertEqual(lm[0][5][0][1], "2880x1800@60.001")
        self.assertEqual(lm[1][5][0][1], "1920x1080@60")
        self.assertEqual(lm[1][5][0][2]["color-mode"].unpack(), 0)
        self.assertEqual(props["layout-mode"].unpack(), 2)

    def test_nothing_to_do(self):
        self.assertIsNone(m.build_config(STATE, 120))

    def test_keeps_leased_monitors(self):
        leased = (7, [(("eDP-1", "SDC", "x", "0"), MODES, {"is-builtin": True}),
                      (("DP-2", "V", "r", "1"), EXT, {"is-for-lease": True})],
                  [(0, 0, 2.0, 0, True, [("eDP-1", "SDC", "x", "0")], {})], {})
        props = m.build_config(leased, 60)[2]
        self.assertEqual(props["monitors-for-lease"].unpack(),
                         [("DP-2", "V", "r", "1")])

    def test_connected_connectors(self):
        self.assertEqual(m.connected_connectors(STATE), ("HDMI-1", "eDP-1"))


class State(unittest.TestCase):
    def setUp(self):
        self.path = os.path.join(tempfile.mkdtemp(), "st")

    def test_roundtrip_and_new_shell(self):
        self.assertIsNone(m.read_state(self.path, ":1.5"))
        m.write_state(self.path, ":1.5", True)
        self.assertIs(m.read_state(self.path, ":1.5"), True)
        self.assertIsNone(m.read_state(self.path, ":1.9"))
        m.write_state(self.path, ":1.5", False)
        self.assertIs(m.read_state(self.path, ":1.5"), False)

    def test_old_format_ignored(self):
        with open(self.path, "w") as f:
            f.write("0")
        self.assertIsNone(m.read_state(self.path, ":1.5"))


if __name__ == "__main__":
    unittest.main()
