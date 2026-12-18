"""Load, validate and interactively create config.ini."""

import configparser
import os
import re
from dataclasses import dataclass, field
from datetime import time
from getpass import getpass
from pathlib import Path

CONFIG_PATH = Path(__file__).resolve().parent / "config.ini"

DAYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]  # index == datetime.weekday()
DEFAULT_GATEWAY_DOMAIN = "tmomail.net"  # T-Mobile email-to-SMS gateway


class ConfigError(Exception):
    pass


@dataclass
class Config:
    # weekday (0=Mon) -> (check_time, send_time)
    schedule: dict[int, tuple[time, time]]
    origin: str
    destination: str
    via: list[str] = field(default_factory=list)
    api_key: str = ""
    gmail_address: str = ""
    gmail_app_password: str = ""
    sms_gateway_address: str = ""


def parse_time(text: str) -> time:
    match = re.fullmatch(r"\s*(\d{1,2}):(\d{2})\s*", text)
    if not match:
        raise ConfigError(f"Invalid time {text!r}: use 24-hour HH:MM, e.g. 06:30")
    hour, minute = int(match[1]), int(match[2])
    if hour > 23 or minute > 59:
        raise ConfigError(f"Invalid time {text!r}: use 24-hour HH:MM, e.g. 06:30")
    return time(hour, minute)


def parse_day_entry(day: str, value: str) -> tuple[time, time]:
    parts = [p.strip() for p in value.split(",")]
    if len(parts) != 2:
        raise ConfigError(f"[schedule] {day}: expected 'check_time, send_time', got {value!r}")
    check, send = parse_time(parts[0]), parse_time(parts[1])
    if send < check:
        raise ConfigError(f"[schedule] {day}: send time {parts[1]} is earlier than check time {parts[0]}")
    return check, send


def _read_parser(path: Path) -> configparser.ConfigParser:
    parser = configparser.ConfigParser(interpolation=None)
    if not parser.read(path, encoding="utf-8"):
        raise ConfigError(f"Config file not found: {path}")
    return parser


def load_config(path: Path = CONFIG_PATH) -> Config:
    parser = _read_parser(path)

    def get(section: str, key: str, required: bool = True) -> str:
        value = parser.get(section, key, fallback="").strip()
        if required and not value:
            raise ConfigError(f"Missing value for [{section}] {key}")
        return value

    if not parser.has_section("schedule"):
        raise ConfigError("Missing [schedule] section")
    schedule = {}
    for day, value in parser.items("schedule"):
        if day not in DAYS:
            raise ConfigError(f"[schedule] unknown day {day!r}; use one of {', '.join(DAYS)}")
        schedule[DAYS.index(day)] = parse_day_entry(day, value)
    if not schedule:
        raise ConfigError("[schedule] has no days; add at least one line like 'mon = 06:30, 06:45'")

    via = [v.strip() for v in get("route", "via", required=False).split("|") if v.strip()]
    return Config(
        schedule=schedule,
        origin=get("route", "origin"),
        destination=get("route", "destination"),
        via=via,
        api_key=get("google", "api_key"),
        gmail_address=get("sms", "gmail_address"),
        gmail_app_password=get("sms", "gmail_app_password").replace(" ", ""),
        sms_gateway_address=get("sms", "sms_gateway_address"),
    )


def render_config(values: dict, schedule: dict[str, tuple[str, str]]) -> str:
    """Build config.ini text (written by hand so the comments survive)."""
    day_lines = "\n".join(f"{day} = {c}, {s}" for day, (c, s) in schedule.items())
    return f"""\
# traffic-helper configuration. This file is not committed to git.
# Re-run `python3 traffic_helper.py --setup` to regenerate it, or edit it directly.

[schedule]
# day = check_time, send_time   (24-hour clock)
# Remove a day's line to skip that day. Valid days: {', '.join(DAYS)}
{day_lines}

[route]
origin = {values['origin']}
destination = {values['destination']}
# Optional "|"-separated places your route passes through, to keep Google on your usual route.
via = {values['via']}

[google]
api_key = {values['api_key']}

[sms]
gmail_address = {values['gmail_address']}
gmail_app_password = {values['gmail_app_password']}
# Email-to-SMS gateway for your phone (T-Mobile: 10-digit number @tmomail.net)
sms_gateway_address = {values['sms_gateway_address']}
"""


def _existing_values(path: Path) -> tuple[dict, dict]:
    """Current config values (if any) to offer as defaults when re-running setup."""
    try:
        parser = _read_parser(path)
    except ConfigError:
        return {}, {}
    values = {
        key: value
        for section in ("route", "google", "sms")
        if parser.has_section(section)
        for key, value in parser.items(section)
    }
    schedule = dict(parser.items("schedule")) if parser.has_section("schedule") else {}
    return values, schedule


def run_setup(path: Path = CONFIG_PATH, ask=input, ask_secret=getpass) -> None:
    """Interactively build config.ini."""
    old, old_schedule = _existing_values(path)

    def prompt(label: str, default: str = "", required: bool = True, secret: bool = False) -> str:
        while True:
            if secret:
                shown = " [keep current]" if default else ""
                answer = ask_secret(f"{label}{shown}: ").strip()
            else:
                shown = f" [{default}]" if default else ""
                answer = ask(f"{label}{shown}: ").strip()
            answer = answer or default
            if answer or not required:
                return answer
            print("  This value is required.")

    def prompt_time(label: str, default: str) -> str:
        while True:
            answer = prompt(label, default)
            try:
                return parse_time(answer).strftime("%H:%M")
            except ConfigError as exc:
                print(f"  {exc}")

    print("\n=== traffic-helper setup ===")
    print("Press Enter to accept the value in [brackets].\n")

    # --- Schedule ---
    default_days = ",".join(old_schedule) or "mon,tue,wed,thu,fri"
    while True:
        days = [d.strip().lower() for d in prompt("Days to check (comma-separated)", default_days).split(",") if d.strip()]
        bad = [d for d in days if d not in DAYS]
        if days and not bad:
            break
        print(f"  Use day names from: {', '.join(DAYS)}")
    days = [d for d in DAYS if d in days]  # normalise order, drop duplicates

    first_old = next(iter(old_schedule.values()), "06:30, 06:45").split(",")
    while True:
        check = prompt_time("Default time to check traffic (HH:MM, 24-hour)", first_old[0].strip())
        send = prompt_time("Default time to send the text if there is traffic", first_old[-1].strip())
        if send >= check:
            break
        print("  The send time must be the same as or later than the check time.")

    schedule = {}
    customize = prompt("Customize times for any day? (y/n)", "n").lower().startswith("y")
    for day in days:
        day_check, day_send = check, send
        if customize:
            prev = [p.strip() for p in old_schedule.get(day, f"{check}, {send}").split(",")]
            while True:
                day_check = prompt_time(f"  {day} check time", prev[0])
                day_send = prompt_time(f"  {day} send time", prev[-1])
                if day_send >= day_check:
                    break
                print("  The send time must be the same as or later than the check time.")
        schedule[day] = (day_check, day_send)

    # --- Route ---
    print()
    values = {
        "origin": prompt("Starting address", old.get("origin", "")),
        "destination": prompt("Destination address", old.get("destination", "")),
        "via": prompt("Places your route passes through, '|'-separated (optional)", old.get("via", ""), required=False),
    }

    # --- Google ---
    print("\nGoogle Maps API key (see README: needs the Routes API enabled).")
    values["api_key"] = prompt("API key", old.get("api_key", ""))

    # --- SMS ---
    print("\nTexts are sent from your Gmail account using an app password (see README).")
    values["gmail_address"] = prompt("Gmail address", old.get("gmail_address", ""))
    values["gmail_app_password"] = prompt(
        "Gmail app password (input hidden)", old.get("gmail_app_password", ""), secret=True
    ).replace(" ", "")
    gateway = old.get("sms_gateway_address", "")
    if not gateway:
        while True:
            digits = re.sub(r"\D", "", prompt("Your 10-digit mobile number"))
            if len(digits) == 10:
                break
            print("  Enter exactly 10 digits, e.g. 5551234567.")
        gateway = f"{digits}@{DEFAULT_GATEWAY_DOMAIN}"
    values["sms_gateway_address"] = prompt("Email-to-SMS gateway address", gateway)

    path.write_text(render_config(values, schedule), encoding="utf-8")
    try:
        os.chmod(path, 0o600)  # holds the app password: owner read/write only
    except OSError:
        pass
    load_config(path)  # sanity check what was written
    print(f"\nSaved {path}")
