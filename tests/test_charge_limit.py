import io
import os
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from unittest import mock

from _load import load

m = load("charge-limit")


class FakeUPower:
    def __init__(self, supported=True, enabled=False):
        self._supported, self._enabled = supported, enabled
        self.calls = []

    def supported(self):
        return self._supported

    def enabled(self):
        return self._enabled if self._supported else None

    def set_enabled(self, on):
        self.calls.append(on)
        self._enabled = on
        return True


def fake_battery(root, limit=100, capacity=90, name="BAT0"):
    d = os.path.join(root, name)
    os.makedirs(d)
    for attr, value in (("type", "Battery"), (m.ATTR, limit),
                        ("capacity", capacity), ("status", "Charging")):
        with open(os.path.join(d, attr), "w") as f:
            f.write(f"{value}\n")
    return d


class ParseLimit(unittest.TestCase):
    def test_values(self):
        self.assertEqual(m.parse_limit("80"), 80)
        self.assertEqual(m.parse_limit("off"), 100)
        self.assertEqual(m.parse_limit("100"), 100)
        self.assertEqual(m.parse_limit("20"), 20)

    def test_rejects(self):
        for bad in ("19", "101", "-5", "eighty", "80.5", ""):
            with self.assertRaises(ValueError, msg=bad):
                m.parse_limit(bad)

    def test_hold_uses_current_level(self):
        self.assertEqual(m.parse_limit("hold", 73), 73)
        self.assertEqual(m.parse_limit("hold", 100), 100)
        with self.assertRaises(ValueError):
            m.parse_limit("hold", 5)  # would allow charging, not hold
        with self.assertRaises(ValueError):
            m.parse_limit("hold", None)


class Sysfs(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp()
        self.cfg = tempfile.mkdtemp()
        env = mock.patch.dict(os.environ, {"XDG_CONFIG_HOME": self.cfg})
        env.start()
        self.addCleanup(env.stop)
        # Fake UPower switch file, so the stamp is under the test's control.
        self.switch = os.path.join(self.cfg, "switch-status")
        self.touch_switch(1000)
        stamp = mock.patch.object(
            m, "switch_stamp", lambda path=None: m.os.stat(self.switch).st_mtime_ns)
        stamp.start()
        self.addCleanup(stamp.stop)

    def touch_switch(self, ns):
        with open(self.switch, "w") as f:
            f.write("1")
        os.utime(self.switch, ns=(ns, ns))

    def test_find_battery_skips_non_batteries(self):
        os.makedirs(os.path.join(self.root, "AC0"))
        with open(os.path.join(self.root, "AC0", "type"), "w") as f:
            f.write("Mains\n")
        bat = fake_battery(self.root, name="BAT1")
        self.assertEqual(m.find_battery(self.root), bat)

    def test_find_battery_none(self):
        self.assertIsNone(m.find_battery(self.root))

    def test_apply_turns_switch_on_and_writes_value(self):
        bat = fake_battery(self.root, limit=100)
        up = FakeUPower(enabled=False)
        self.assertEqual(m.apply_limit(bat, up, 60), 0)
        self.assertEqual(up.calls, [True])
        self.assertEqual(m.read_int(os.path.join(bat, m.ATTR)), 60)

    def test_apply_100_turns_switch_off(self):
        bat = fake_battery(self.root, limit=80)
        up = FakeUPower(enabled=True)
        self.assertEqual(m.apply_limit(bat, up, 100), 0)
        self.assertEqual(up.calls, [False])

    def test_apply_without_upower_support(self):
        bat = fake_battery(self.root, limit=100)
        up = FakeUPower(supported=False)
        self.assertEqual(m.apply_limit(bat, up, 70), 0)
        self.assertEqual(up.calls, [])

    def test_apply_permission_error(self):
        bat = fake_battery(self.root)
        with mock.patch.object(m, "write_limit", side_effect=PermissionError):
            with redirect_stderr(io.StringIO()) as err:
                self.assertEqual(m.apply_limit(bat, FakeUPower(), 60), 1)
        self.assertIn("install-system.sh", err.getvalue())

    def test_apply_reports_firmware_mismatch(self):
        bat = fake_battery(self.root)
        with mock.patch.object(m, "write_limit", return_value=80):
            with redirect_stderr(io.StringIO()):
                self.assertEqual(m.apply_limit(bat, FakeUPower(), 60), 1)

    def test_save_and_load(self):
        path = m.config_path()
        self.assertIsNone(m.load_saved(path))
        m.save(path, 65, 1234)
        self.assertEqual(m.load_saved(path), (65, 1234))
        m.save(path, 65, None)
        self.assertEqual(m.load_saved(path), (65, None))
        for bad in ("999\n", "abc\n", "60 xyz\n"):
            with open(path, "w") as f:
                f.write(bad)
            self.assertIsNone(m.load_saved(path), bad)
        with open(path, "w") as f:
            f.write("70\n")  # first version's format
        self.assertEqual(m.load_saved(path), (70, None))

    def test_restore_applies_saved_value(self):
        bat = fake_battery(self.root, limit=80)
        m.save(m.config_path(), 60, m.switch_stamp())
        self.assertEqual(m.restore(bat, FakeUPower(enabled=True)), 0)
        self.assertEqual(m.read_int(os.path.join(bat, m.ATTR)), 60)

    def test_restore_respects_gnome_switch_off(self):
        bat = fake_battery(self.root, limit=100)
        m.save(m.config_path(), 60, m.switch_stamp())
        up = FakeUPower(enabled=False)
        self.assertEqual(m.restore(bat, up), 0)
        self.assertEqual(m.read_int(os.path.join(bat, m.ATTR)), 100)
        self.assertEqual(up.calls, [])

    def test_restore_respects_gnome_switch_on_after_off(self):
        # `charge-limit off` saved 100, then the switch was turned on in
        # Settings (limit 80): login must not turn it back off.
        bat = fake_battery(self.root, limit=80)
        m.save(m.config_path(), 100, m.switch_stamp())
        up = FakeUPower(enabled=True)
        self.assertEqual(m.restore(bat, up), 0)
        self.assertEqual(m.read_int(os.path.join(bat, m.ATTR)), 80)
        self.assertEqual(up.calls, [])

    def test_restore_respects_switch_toggled_off_and_on(self):
        # `charge-limit 60`, then switch off and on in Settings (limit 80):
        # the switch is the latest choice, so login must keep 80.
        bat = fake_battery(self.root, limit=80)
        m.save(m.config_path(), 60, m.switch_stamp())
        self.touch_switch(2000)
        self.assertEqual(m.restore(bat, FakeUPower(enabled=True)), 0)
        self.assertEqual(m.read_int(os.path.join(bat, m.ATTR)), 80)

    def test_switch_flip_failure_writes_nothing(self):
        bat = fake_battery(self.root, limit=100)
        up = FakeUPower(enabled=False)
        up.set_enabled = lambda on: False  # e.g. polkit refuses over SSH
        with redirect_stderr(io.StringIO()):
            self.assertEqual(m.apply_limit(bat, up, 60), 1)
        self.assertEqual(m.read_int(os.path.join(bat, m.ATTR)), 100)

    def test_failed_write_keeps_previous_choice_restorable(self):
        bat = fake_battery(self.root, limit=60)
        m.save(m.config_path(), 60, m.switch_stamp())
        up = FakeUPower(enabled=True)

        def flip(on):  # each real flip rewrites UPower's status file
            up.calls.append(on)
            up._enabled = on
            self.touch_switch(5000 + len(up.calls))
            return True
        up.set_enabled = flip
        with mock.patch.object(m, "find_battery", return_value=bat), \
                mock.patch.object(m, "UPower", lambda b: up), \
                mock.patch.object(m, "write_limit", side_effect=PermissionError), \
                redirect_stderr(io.StringIO()), \
                redirect_stdout(io.StringIO()) as out:
            self.assertEqual(m.main(["off"]), 1)
        self.assertEqual(out.getvalue(), "")  # no success message
        self.assertEqual(up.calls, [False, True])
        with open(os.path.join(bat, m.ATTR), "w") as f:
            f.write("80\n")  # UPower's own value after switching back on
        self.assertEqual(m.restore(bat, up), 0)
        self.assertEqual(m.read_int(os.path.join(bat, m.ATTR)), 60)

    def test_toggle_detected_without_upower(self):
        # Switch toggled, then UPower not answering at login: the status
        # file still shows the toggle, so the old value must not come back.
        bat = fake_battery(self.root, limit=80)
        m.save(m.config_path(), 60, m.switch_stamp())
        self.touch_switch(7000)
        self.assertEqual(m.restore(bat, FakeUPower(supported=False)), 0)
        self.assertEqual(m.read_int(os.path.join(bat, m.ATTR)), 80)

    def test_legacy_value_older_than_switch_toggle(self):
        bat = fake_battery(self.root, limit=80)
        path = m.config_path()
        m.save(path, 60, None)  # saved before the GNOME switch existed
        os.utime(path, ns=(6000, 6000))
        self.touch_switch(7000)  # switch turned on afterwards
        self.assertEqual(m.restore(bat, FakeUPower(enabled=True)), 0)
        self.assertEqual(m.read_int(os.path.join(bat, m.ATTR)), 80)
        os.utime(path, ns=(8000, 8000))  # value saved after the toggle
        self.assertEqual(m.restore(bat, FakeUPower(enabled=True)), 0)
        self.assertEqual(m.read_int(os.path.join(bat, m.ATTR)), 60)

    def test_refuses_root(self):
        with mock.patch.object(m.os, "geteuid", return_value=0), \
                redirect_stderr(io.StringIO()) as err:
            self.assertEqual(m.main(["60"]), 1)
        self.assertIn("without sudo", err.getvalue())

    def test_show_matches_restore(self):
        bat = fake_battery(self.root, limit=80)
        m.save(m.config_path(), 60, m.switch_stamp())
        self.touch_switch(3000)
        with mock.patch.object(m, "find_battery", return_value=bat), \
                mock.patch.object(m, "UPower",
                                  lambda b: FakeUPower(enabled=True)), \
                redirect_stdout(io.StringIO()) as out:
            m.main([])
        self.assertIn("toggled since", out.getvalue())
        self.assertNotIn("next login", out.getvalue())

    def test_restore_never_flips_switch(self):
        bat = fake_battery(self.root, limit=80)
        m.save(m.config_path(), 60, m.switch_stamp())
        up = FakeUPower(enabled=True)
        m.restore(bat, up)
        self.assertEqual(up.calls, [])

    def test_failed_write_puts_switch_back(self):
        bat = fake_battery(self.root, limit=100)
        up = FakeUPower(enabled=False)
        with mock.patch.object(m, "write_limit", side_effect=PermissionError), \
                redirect_stderr(io.StringIO()):
            self.assertEqual(m.apply_limit(bat, up, 60), 1)
        self.assertEqual(up.calls, [True, False])
        self.assertFalse(up.enabled())

    def test_help_without_battery(self):
        with mock.patch.object(m, "find_battery", return_value=None), \
                redirect_stdout(io.StringIO()) as out:
            self.assertEqual(m.main(["--help"]), 0)
        self.assertIn("charge-limit", out.getvalue())

    def test_restore_nothing_saved(self):
        bat = fake_battery(self.root, limit=80)
        self.assertEqual(m.restore(bat, FakeUPower(enabled=True)), 0)
        self.assertEqual(m.read_int(os.path.join(bat, m.ATTR)), 80)

    def test_main_sets_and_saves(self):
        bat = fake_battery(self.root, limit=100, capacity=77)
        with mock.patch.object(m, "find_battery", return_value=bat), \
                mock.patch.object(m, "UPower", lambda b: FakeUPower()), \
                redirect_stdout(io.StringIO()):
            self.assertEqual(m.main(["hold"]), 0)
        self.assertEqual(m.read_int(os.path.join(bat, m.ATTR)), 77)
        self.assertEqual(m.load_saved(m.config_path()), (77, m.switch_stamp()))

    def test_main_bad_value_changes_nothing(self):
        bat = fake_battery(self.root, limit=80)
        with mock.patch.object(m, "find_battery", return_value=bat), \
                mock.patch.object(m, "UPower", lambda b: FakeUPower()), \
                redirect_stderr(io.StringIO()):
            self.assertEqual(m.main(["5"]), 2)
        self.assertEqual(m.read_int(os.path.join(bat, m.ATTR)), 80)


if __name__ == "__main__":
    unittest.main()
