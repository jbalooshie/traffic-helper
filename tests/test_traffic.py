import io
import json
import unittest
import urllib.error
from datetime import time
from unittest import mock

import traffic
from config import Config
from notify import SMS_MAX_CHARS, format_message
from traffic import TrafficError, TrafficResult, build_request, check_traffic, parse_response

CFG = Config(schedule={0: (time(7), time(7, 15))}, origin="A", destination="B", api_key="k")


def route(duration, static, speeds=()):
    return {"routes": [{
        "duration": f"{duration}s",
        "staticDuration": f"{static}s",
        "travelAdvisory": {"speedReadingIntervals": [{"speed": s} for s in speeds]},
    }]}


class ParseTests(unittest.TestCase):
    def test_no_traffic(self):
        r = parse_response(route(1320, 1320, ["NORMAL", "NORMAL"]))
        self.assertFalse(r.has_traffic)

    def test_small_noise_is_not_traffic(self):
        self.assertFalse(parse_response(route(1340, 1320, ["NORMAL"])).has_traffic)

    def test_slow_segment(self):
        r = parse_response(route(1330, 1320, ["NORMAL", "SLOW"]))
        self.assertTrue(r.has_traffic)
        self.assertEqual((r.slow_segments, r.jam_segments), (1, 0))

    def test_jam(self):
        r = parse_response(route(2040, 1320, ["SLOW", "TRAFFIC_JAM", "TRAFFIC_JAM", "NORMAL"]))
        self.assertTrue(r.has_traffic)
        self.assertEqual((r.slow_segments, r.jam_segments, r.delay_minutes), (1, 2, 12))

    def test_delay_without_segments(self):
        self.assertTrue(parse_response(route(1500, 1320)).has_traffic)

    def test_no_route(self):
        with self.assertRaises(TrafficError):
            parse_response({})

    def test_missing_advisory(self):
        r = parse_response({"routes": [{"duration": "600s", "staticDuration": "600s"}]})
        self.assertFalse(r.has_traffic)


class RequestTests(unittest.TestCase):
    def test_body(self):
        body = build_request(Config(schedule={}, origin="A", destination="B", via=["X"]))
        self.assertEqual(body["routingPreference"], "TRAFFIC_AWARE_OPTIMAL")
        self.assertEqual(body["extraComputations"], ["TRAFFIC_ON_POLYLINE"])
        self.assertEqual(body["intermediates"], [{"address": "X", "via": True}])
        self.assertNotIn("intermediates", build_request(CFG))

    def test_http_error_message(self):
        err = urllib.error.HTTPError(
            traffic.ROUTES_URL, 403, "Forbidden", {},
            io.BytesIO(json.dumps({"error": {"message": "API key not valid"}}).encode()),
        )
        with mock.patch("urllib.request.urlopen", side_effect=err):
            with self.assertRaisesRegex(TrafficError, "403: API key not valid"):
                check_traffic(CFG)

    def test_network_error(self):
        with mock.patch("urllib.request.urlopen", side_effect=urllib.error.URLError("no network")):
            with self.assertRaisesRegex(TrafficError, "Could not reach"):
                check_traffic(CFG)


class MessageTests(unittest.TestCase):
    def test_format(self):
        msg = format_message(TrafficResult(2040, 1320, 3, 2))
        self.assertEqual(msg, "Traffic on commute: 34 min (normally 22). 2 jammed, 3 slow stretches. Leave early!")
        self.assertLessEqual(len(msg), SMS_MAX_CHARS)

    def test_format_delay_only(self):
        self.assertEqual(format_message(TrafficResult(1500, 1320, 0, 0)),
                         "Traffic on commute: 25 min (normally 22). Leave early!")


if __name__ == "__main__":
    unittest.main()
