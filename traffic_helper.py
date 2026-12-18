#!/usr/bin/env python3
"""traffic-helper: text yourself when there is traffic on your morning commute.

Usage:
    python3 traffic_helper.py              run the daily scheduler (first run creates config.ini)
    python3 traffic_helper.py --setup      (re)create config.ini interactively
    python3 traffic_helper.py --check-now  check traffic once and print the result
    python3 traffic_helper.py --test-sms   send a test text message
"""

import argparse
import logging
import sys
import time as time_mod
from datetime import date, datetime, timedelta
from pathlib import Path

from config import CONFIG_PATH, DAYS, Config, ConfigError, load_config, run_setup
from notify import format_message, send_sms
from traffic import TrafficError, TrafficResult, check_traffic

RETRIES = 3
RETRY_DELAY_S = 60

log = logging.getLogger("traffic-helper")


def next_run(cfg: Config, now: datetime) -> tuple[datetime, datetime]:
    """The next (check, send) datetimes strictly after `now`."""
    for offset in range(8):
        day: date = now.date() + timedelta(days=offset)
        times = cfg.schedule.get(day.weekday())
        if times:
            check = datetime.combine(day, times[0])
            if check > now:
                return check, datetime.combine(day, times[1])
    raise ConfigError("No scheduled days")  # unreachable: load_config requires at least one


def sleep_until(target: datetime) -> None:
    # Sleep in short steps so a clock correction (the Pi has no battery-backed
    # clock and syncs over the network after boot) can't make us oversleep.
    while (remaining := (target - datetime.now()).total_seconds()) > 0:
        time_mod.sleep(min(remaining, 60))


def with_retries(action, what: str):
    for attempt in range(1, RETRIES + 1):
        try:
            return action()
        except Exception as exc:  # network, API and SMTP errors all get retried
            log.warning("%s failed (attempt %d/%d): %s", what, attempt, RETRIES, exc)
            if attempt < RETRIES:
                time_mod.sleep(RETRY_DELAY_S)
    return None


def describe(result: TrafficResult) -> str:
    return (
        f"{round(result.duration_s / 60)} min now, {round(result.normal_duration_s / 60)} min normally "
        f"(+{result.delay_minutes}); {result.jam_segments} jammed, {result.slow_segments} slow stretches"
    )


def run_once(cfg: Config, send_at: datetime) -> None:
    result = with_retries(lambda: check_traffic(cfg), "Traffic check")
    if result is None:
        log.error("Traffic check failed after %d attempts", RETRIES)
        with_retries(
            lambda: send_sms(cfg, "traffic-helper: traffic check failed this morning. Check your route manually."),
            "Failure text",
        )
        return

    log.info("Traffic: %s", describe(result))
    if not result.has_traffic:
        log.info("No traffic; no text sent")
        return

    if send_at > datetime.now():
        log.info("Traffic found; text will be sent at %s", send_at.strftime("%H:%M"))
        sleep_until(send_at)
    text = format_message(result)
    if with_retries(lambda: send_sms(cfg, text) or True, "Sending text"):
        log.info("Sent: %s", text)
    else:
        log.error("Could not send the traffic text after %d attempts", RETRIES)


def run_scheduler(config_path: Path) -> None:
    while True:
        cfg = load_config(config_path)  # re-read each cycle so edits take effect
        check_at, send_at = next_run(cfg, datetime.now())
        log.info("Next check: %s %s", DAYS[check_at.weekday()], check_at.strftime("%Y-%m-%d %H:%M"))
        sleep_until(check_at)
        cfg = load_config(config_path)
        run_once(cfg, send_at)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Text yourself when there is traffic on your commute.")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--setup", action="store_true", help="create or update config.ini interactively")
    group.add_argument("--check-now", action="store_true", help="check traffic once and print the result")
    group.add_argument("--test-sms", action="store_true", help="send a test text message")
    parser.add_argument("--config", type=Path, default=CONFIG_PATH, help="path to config.ini")
    args = parser.parse_args(argv)

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s",
                        datefmt="%Y-%m-%d %H:%M:%S")

    try:
        if args.setup or not args.config.exists():
            if not sys.stdin.isatty():
                log.error("No config at %s. Run `python3 traffic_helper.py --setup` in a terminal first.",
                          args.config)
                return 1
            run_setup(args.config)
            if args.setup:
                return 0

        cfg = load_config(args.config)

        if args.check_now:
            result = check_traffic(cfg)
            print(describe(result))
            print("Traffic detected; would text:" if result.has_traffic else "No traffic.")
            if result.has_traffic:
                print(f"  {format_message(result)}")
            return 0

        if args.test_sms:
            send_sms(cfg, "traffic-helper test message: texts are working.")
            print(f"Test text sent to {cfg.sms_gateway_address}")
            return 0

        run_scheduler(args.config)
    except ConfigError as exc:
        log.error("Config problem: %s", exc)
        return 1
    except TrafficError as exc:
        log.error("%s", exc)
        return 1
    except OSError as exc:  # includes smtplib errors such as a rejected app password
        log.error("Could not send text: %s", exc)
        return 1
    except (KeyboardInterrupt, EOFError):
        print("\nCancelled.")
        return 130
    return 0


if __name__ == "__main__":
    sys.exit(main())
