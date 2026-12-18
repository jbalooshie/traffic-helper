import tempfile
import unittest
from datetime import time
from pathlib import Path

from config import ConfigError, load_config, parse_day_entry, parse_time, render_config, run_setup

VALUES = {
    "origin": "1 Home St, Town, ST",
    "destination": "2 Work Ave, Town, ST",
    "via": "I-95 N | Exit 12",
    "api_key": "key123",
    "gmail_address": "me@gmail.com",
    "gmail_app_password": "abcdefghijklmnop",
    "sms_gateway_address": "5551234567@tmomail.net",
}


class ParseTests(unittest.TestCase):
    def test_parse_time(self):
        self.assertEqual(parse_time("06:30"), time(6, 30))
        self.assertEqual(parse_time(" 7:05 "), time(7, 5))
        for bad in ("6.30", "24:00", "12:60", "", "noon"):
            with self.assertRaises(ConfigError):
                parse_time(bad)

    def test_day_entry(self):
        self.assertEqual(parse_day_entry("mon", "07:00, 07:15"), (time(7), time(7, 15)))
        self.assertEqual(parse_day_entry("mon", "07:00,07:00"), (time(7), time(7)))
        with self.assertRaises(ConfigError):
            parse_day_entry("mon", "07:15, 07:00")  # send before check
        with self.assertRaises(ConfigError):
            parse_day_entry("mon", "07:15")


class LoadTests(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.path = Path(self.dir.name) / "config.ini"

    def tearDown(self):
        self.dir.cleanup()

    def write(self, schedule, **overrides):
        self.path.write_text(render_config({**VALUES, **overrides}, schedule), encoding="utf-8")

    def test_round_trip_with_per_day_times(self):
        self.write({"mon": ("07:00", "07:15"), "tue": ("06:30", "06:45")})
        cfg = load_config(self.path)
        self.assertEqual(cfg.schedule, {0: (time(7), time(7, 15)), 1: (time(6, 30), time(6, 45))})
        self.assertEqual(cfg.via, ["I-95 N", "Exit 12"])
        self.assertEqual(cfg.sms_gateway_address, "5551234567@tmomail.net")

    def test_password_with_percent_and_spaces(self):
        self.write({"mon": ("07:00", "07:15")}, gmail_app_password="ab%d efgh")
        self.assertEqual(load_config(self.path).gmail_app_password, "ab%defgh")

    def test_empty_via(self):
        self.write({"fri": ("06:00", "06:00")}, via="")
        self.assertEqual(load_config(self.path).via, [])

    def test_errors(self):
        self.write({"funday": ("07:00", "07:15")})
        with self.assertRaisesRegex(ConfigError, "unknown day"):
            load_config(self.path)
        self.write({})
        with self.assertRaisesRegex(ConfigError, "no days"):
            load_config(self.path)
        self.write({"mon": ("07:00", "07:15")}, api_key="")
        with self.assertRaisesRegex(ConfigError, "api_key"):
            load_config(self.path)
        with self.assertRaisesRegex(ConfigError, "not found"):
            load_config(Path(self.dir.name) / "missing.ini")


class SetupTests(unittest.TestCase):
    def test_interactive_setup_with_custom_day(self):
        answers = iter([
            "mon,tue",          # days
            "06:30", "06:45",   # default times
            "y",                # customize
            "07:00", "07:15",   # mon
            "", "",             # tue -> defaults
            "1 Home St", "2 Work Ave", "",  # route
            "key123",
            "me@gmail.com",
            "(555) 123-4567",
            "",                 # accept suggested gateway
        ])
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "config.ini"
            run_setup(path, ask=lambda _: next(answers), ask_secret=lambda _: "abcd efgh ijkl mnop")
            cfg = load_config(path)
        self.assertEqual(cfg.schedule, {0: (time(7), time(7, 15)), 1: (time(6, 30), time(6, 45))})
        self.assertEqual(cfg.sms_gateway_address, "5551234567@tmomail.net")
        self.assertEqual(cfg.gmail_app_password, "abcdefghijklmnop")


if __name__ == "__main__":
    unittest.main()
