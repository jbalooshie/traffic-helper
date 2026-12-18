"""Send text messages through Gmail to an email-to-SMS gateway."""

import smtplib
from email.message import EmailMessage

from config import Config
from traffic import TrafficResult

SMTP_HOST = "smtp.gmail.com"
SMTP_PORT = 465
SMS_MAX_CHARS = 160


def format_message(result: TrafficResult) -> str:
    now = round(result.duration_s / 60)
    normal = round(result.normal_duration_s / 60)
    parts = [f"Traffic on commute: {now} min (normally {normal})."]
    stretches = []
    if result.jam_segments:
        stretches.append(f"{result.jam_segments} jammed")
    if result.slow_segments:
        stretches.append(f"{result.slow_segments} slow")
    if stretches:
        parts.append(f"{', '.join(stretches)} stretches.")
    parts.append("Leave early!")
    return " ".join(parts)[:SMS_MAX_CHARS]


def send_sms(cfg: Config, text: str, timeout: float = 30) -> None:
    msg = EmailMessage()
    msg["From"] = cfg.gmail_address
    msg["To"] = cfg.sms_gateway_address
    msg.set_content(text[:SMS_MAX_CHARS])
    with smtplib.SMTP_SSL(SMTP_HOST, SMTP_PORT, timeout=timeout) as smtp:
        smtp.login(cfg.gmail_address, cfg.gmail_app_password)
        smtp.send_message(msg)
