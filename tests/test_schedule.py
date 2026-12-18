import unittest
from datetime import datetime, time
from unittest import mock

import traffic_helper
from config import Config
from traffic import TrafficResult
from traffic_helper import next_run, run_once

# 2026-12-14 is a Monday
CFG = Config(
    schedule={0: (time(7, 0), time(7, 15)), 1: (time(6, 30), time(6, 45))},
    origin="A", destination="B",
)


class NextRunTests(unittest.TestCase):
    def test_later_today(self):
        self.assertEqual(next_run(CFG, datetime(2026, 12, 14, 5, 0)),
                         (datetime(2026, 12, 14, 7, 0), datetime(2026, 12, 14, 7, 15)))

    def test_per_day_times(self):
        self.assertEqual(next_run(CFG, datetime(2026, 12, 14, 7, 0)),  # exactly at Mon check -> Tue
                         (datetime(2026, 12, 15, 6, 30), datetime(2026, 12, 15, 6, 45)))

    def test_wraps_to_next_week(self):
        self.assertEqual(next_run(CFG, datetime(2026, 12, 15, 9, 0))[0], datetime(2026, 12, 21, 7, 0))

    def test_same_day_next_week(self):
        only_mon = Config(schedule={0: (time(7), time(7))}, origin="A", destination="B")
        self.assertEqual(next_run(only_mon, datetime(2026, 12, 14, 8, 0))[0], datetime(2026, 12, 21, 7, 0))


@mock.patch.object(traffic_helper.time_mod, "sleep")
@mock.patch.object(traffic_helper, "sleep_until")
@mock.patch.object(traffic_helper, "send_sms")
class RunOnceTests(unittest.TestCase):
    past = datetime(2000, 1, 1)

    def test_no_traffic_no_text(self, send, _until, _sleep):
        with mock.patch.object(traffic_helper, "check_traffic", return_value=TrafficResult(600, 600, 0, 0)):
            run_once(CFG, self.past)
        send.assert_not_called()

    def test_traffic_waits_then_texts(self, send, until, _sleep):
        future = datetime(2999, 1, 1)
        with mock.patch.object(traffic_helper, "check_traffic", return_value=TrafficResult(900, 600, 1, 0)):
            run_once(CFG, future)
        until.assert_called_once_with(future)
        send.assert_called_once()
        self.assertIn("15 min", send.call_args[0][1])

    def test_check_failure_retries_then_sends_failure_text(self, send, _until, sleep):
        with mock.patch.object(traffic_helper, "check_traffic", side_effect=OSError("down")) as check:
            run_once(CFG, self.past)
        self.assertEqual(check.call_count, traffic_helper.RETRIES)
        self.assertEqual(sleep.call_count, traffic_helper.RETRIES - 1)
        self.assertIn("failed", send.call_args[0][1])


if __name__ == "__main__":
    unittest.main()
