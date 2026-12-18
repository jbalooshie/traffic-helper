"""Query the Google Maps Routes API for current traffic on the configured route."""

import json
import urllib.error
import urllib.request
from dataclasses import dataclass

from config import Config

ROUTES_URL = "https://routes.googleapis.com/directions/v2:computeRoutes"
FIELD_MASK = ",".join([
    "routes.duration",
    "routes.staticDuration",
    "routes.travelAdvisory.speedReadingIntervals",
    "routes.polyline.encodedPolyline",
])


class TrafficError(Exception):
    pass


@dataclass
class TrafficResult:
    duration_s: int         # expected travel time with current traffic
    normal_duration_s: int  # travel time without traffic
    slow_segments: int
    jam_segments: int

    @property
    def delay_minutes(self) -> int:
        return max(0, round((self.duration_s - self.normal_duration_s) / 60))

    @property
    def has_traffic(self) -> bool:
        # "Any slowdown": a slow/jammed stretch, or at least a minute of delay.
        return self.slow_segments > 0 or self.jam_segments > 0 or self.delay_minutes >= 1


def build_request(cfg: Config) -> dict:
    body = {
        "origin": {"address": cfg.origin},
        "destination": {"address": cfg.destination},
        "travelMode": "DRIVE",
        "routingPreference": "TRAFFIC_AWARE_OPTIMAL",
        "extraComputations": ["TRAFFIC_ON_POLYLINE"],
    }
    if cfg.via:
        body["intermediates"] = [{"address": place, "via": True} for place in cfg.via]
    return body


def _seconds(value: str) -> int:
    # The API returns durations like "1234s".
    return int(float(value.rstrip("s")))


def parse_response(data: dict) -> TrafficResult:
    routes = data.get("routes")
    if not routes:
        raise TrafficError("Google returned no route; check the origin/destination addresses")
    route = routes[0]
    try:
        duration = _seconds(route["duration"])
        normal = _seconds(route.get("staticDuration", route["duration"]))
    except (KeyError, ValueError) as exc:
        raise TrafficError(f"Unexpected response from Google: {exc}") from exc

    intervals = route.get("travelAdvisory", {}).get("speedReadingIntervals", [])
    slow = sum(1 for i in intervals if i.get("speed") == "SLOW")
    jam = sum(1 for i in intervals if i.get("speed") == "TRAFFIC_JAM")
    return TrafficResult(duration, normal, slow, jam)


def check_traffic(cfg: Config, timeout: float = 30) -> TrafficResult:
    request = urllib.request.Request(
        ROUTES_URL,
        data=json.dumps(build_request(cfg)).encode(),
        headers={
            "Content-Type": "application/json",
            "X-Goog-Api-Key": cfg.api_key,
            "X-Goog-FieldMask": FIELD_MASK,
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            data = json.load(response)
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode(errors="replace")
        try:
            detail = json.loads(detail)["error"]["message"]
        except (ValueError, KeyError, TypeError):
            pass
        raise TrafficError(f"Google Routes API error {exc.code}: {detail}") from exc
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise TrafficError(f"Could not reach Google Routes API: {exc}") from exc
    except ValueError as exc:
        raise TrafficError(f"Invalid JSON from Google Routes API: {exc}") from exc
    return parse_response(data)
