"""Sends email and SMS alerts for new high-severity anomalies, with rate limits, and keeps a
log of every attempt."""

from __future__ import annotations

import json
import logging
import os
import smtplib
import urllib.request
from datetime import datetime, timedelta
from email.message import EmailMessage

from sqlalchemy import select

from app.config import BUILDING_ID, BUILDING_NAME
from app.db import AlertLog, Anomaly, Reading, session_scope

log = logging.getLogger(__name__)

# Older anomalies are history by the time anyone reads the alert.
RECENT_WINDOW = timedelta(hours=6)
SMS_MAX_CHARS = 320
DETAIL_MAX_CHARS = 200
SEND_TIMEOUT_SECS = 15
# Delivered alerts that count towards the rate limits.
COUNTED_STATUSES = ("sent", "logged")


def _env_list(name: str) -> list[str]:
    return [item.strip() for item in os.environ.get(name, "").split(",") if item.strip()]


def settings() -> dict:
    """Alert settings, read from the environment each call so they can change without a restart."""
    env = os.environ.get
    return {
        "email_to": _env_list("GRIDSENTRY_ALERT_EMAIL_TO"),
        "smtp_host": env("GRIDSENTRY_SMTP_HOST", ""),
        "smtp_port": int(env("GRIDSENTRY_SMTP_PORT", "587")),
        "smtp_user": env("GRIDSENTRY_SMTP_USER", ""),
        "smtp_password": env("GRIDSENTRY_SMTP_PASSWORD", ""),
        "smtp_from": env("GRIDSENTRY_SMTP_FROM", "") or env("GRIDSENTRY_SMTP_USER", "") or "gridsentry@localhost",
        "sms_webhook_url": env("GRIDSENTRY_SMS_WEBHOOK_URL", ""),
        "sms_to": _env_list("GRIDSENTRY_SMS_TO"),
        "cooldown_minutes": int(env("GRIDSENTRY_ALERT_COOLDOWN_MIN", "60")),
        "max_per_hour": int(env("GRIDSENTRY_ALERT_MAX_PER_HOUR", "6")),
    }


def _email_enabled(s: dict) -> bool:
    return bool(s["smtp_host"] and s["email_to"])


def _sms_enabled(s: dict) -> bool:
    return bool(s["sms_webhook_url"] and s["sms_to"])


def public_settings() -> dict:
    """What the dashboard may show: which channels are on, never the addresses or passwords."""
    s = settings()
    return {
        "email_enabled": _email_enabled(s),
        "sms_enabled": _sms_enabled(s),
        "email_recipients": len(s["email_to"]),
        "sms_recipients": len(s["sms_to"]),
        "cooldown_minutes": s["cooldown_minutes"],
        "max_per_hour": s["max_per_hour"],
        "min_severity": "high",
    }


def _send_email(subject: str, body: str, s: dict) -> None:
    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = s["smtp_from"]
    msg["To"] = ", ".join(s["email_to"])
    msg.set_content(body)
    with smtplib.SMTP(s["smtp_host"], s["smtp_port"], timeout=SEND_TIMEOUT_SECS) as smtp:
        smtp.ehlo()
        if smtp.has_extn("starttls"):
            smtp.starttls()
            smtp.ehlo()
        if s["smtp_user"]:
            smtp.login(s["smtp_user"], s["smtp_password"])
        smtp.send_message(msg)


def _send_sms(body: str, s: dict) -> None:
    payload = json.dumps({"to": s["sms_to"], "message": body[:SMS_MAX_CHARS]}).encode()
    req = urllib.request.Request(
        s["sms_webhook_url"], data=payload, headers={"Content-Type": "application/json"}, method="POST"
    )
    with urllib.request.urlopen(req, timeout=SEND_TIMEOUT_SECS) as resp:
        if resp.status >= 300:
            raise RuntimeError(f"sms webhook returned {resp.status}")


def _deliver(subject: str, body: str) -> list[tuple[str, str, str | None]]:
    """Send through every configured channel. Returns (channel, status, detail) rows."""
    s = settings()
    channels = []
    if _email_enabled(s):
        channels.append(("email", lambda: _send_email(subject, body, s)))
    if _sms_enabled(s):
        channels.append(("sms", lambda: _send_sms(f"{subject}: {body}", s)))

    outcomes: list[tuple[str, str, str | None]] = []
    for channel, send in channels:
        try:
            send()
            outcomes.append((channel, "sent", None))
        except Exception as exc:  # one failing channel must not stop the others
            log.warning("alert %s failed: %s", channel, exc)
            outcomes.append((channel, "failed", str(exc)[:DETAIL_MAX_CHARS]))
    if not outcomes:
        log.info("ALERT (no channel configured) %s | %s", subject, body.replace("\n", " | "))
        outcomes.append(("log", "logged", None))
    return outcomes


def _delivered_since(session, since: datetime, floor: int | None = None) -> int:
    stmt = select(AlertLog.id).where(
        AlertLog.building_id == BUILDING_ID,
        AlertLog.created_at >= since,
        AlertLog.status.in_(COUNTED_STATUSES),
        AlertLog.anomaly_id.is_not(None),
    )
    if floor is not None:
        stmt = stmt.where(AlertLog.floor == floor)
    return len(session.execute(stmt).all())


def _message(floor: int, rows: list[Anomaly]) -> tuple[str, str]:
    top = max(rows, key=lambda r: abs(r.value - r.expected))
    plural = "y" if len(rows) == 1 else "ies"
    subject = f"[GridSentry] High-severity anomaly on floor {floor}"
    lines = [
        f"{BUILDING_NAME}, floor {floor}: {len(rows)} high-severity anomal{plural} detected.",
        f"Largest deviation at {top.ts:%Y-%m-%d %H:%M}: {top.value:.2f} kWh against {top.expected:.2f} kWh expected "
        f"(detected by {top.method.replace('_', ' ')}).",
        "Open the Anomalies page to acknowledge or resolve it.",
    ]
    return subject, "\n".join(lines)


def _log_attempt(session, floor: int, anomaly_id: int | None, channel: str, status: str, subject: str, detail):
    session.add(
        AlertLog(
            building_id=BUILDING_ID,
            floor=floor,
            anomaly_id=anomaly_id,
            channel=channel,
            status=status,
            subject=subject,
            detail=detail,
        )
    )


def _pending_by_floor(session) -> dict[int, list[Anomaly]]:
    """Open high-severity anomalies, not alerted yet, close to each floor's newest reading."""
    alerted = set(session.execute(select(AlertLog.anomaly_id).where(AlertLog.anomaly_id.is_not(None))).scalars())
    candidates = (
        session.execute(
            select(Anomaly)
            .where(Anomaly.building_id == BUILDING_ID, Anomaly.severity == "high", Anomaly.status == "open")
            .order_by(Anomaly.ts.desc())
        )
        .scalars()
        .all()
    )

    newest_reading: dict[int, datetime | None] = {}
    pending: dict[int, list[Anomaly]] = {}
    for row in candidates:
        if row.id in alerted:
            continue
        if row.floor not in newest_reading:
            newest_reading[row.floor] = session.execute(
                select(Reading.ts).where(Reading.floor == row.floor).order_by(Reading.ts.desc()).limit(1)
            ).scalar_one_or_none()
        newest = newest_reading[row.floor]
        if newest is not None and newest - row.ts <= RECENT_WINDOW:
            pending.setdefault(row.floor, []).append(row)
    return pending


def _suppression_reason(session, floor: int, now: datetime, s: dict) -> str | None:
    if _delivered_since(session, now - timedelta(minutes=s["cooldown_minutes"]), floor) > 0:
        return "floor cooldown"
    if _delivered_since(session, now - timedelta(hours=1)) >= s["max_per_hour"]:
        return "hourly cap reached"
    return None


def dispatch_pending() -> dict:
    """Alert on recent, open, high-severity anomalies that have not been alerted yet.

    Rate limits: one alert per floor per cooldown window, and a cap per hour for the whole building.
    Anomalies that miss out are logged as suppressed so they are not retried forever.
    """
    s = settings()
    now = datetime.utcnow()
    summary = {"sent": 0, "logged": 0, "failed": 0, "suppressed": 0}
    with session_scope() as session:
        for floor, rows in sorted(_pending_by_floor(session).items()):
            subject, body = _message(floor, rows)
            reason = _suppression_reason(session, floor, now, s)
            if reason:
                for r in rows:
                    _log_attempt(session, floor, r.id, "all", "suppressed", subject, reason)
                summary["suppressed"] += len(rows)
                continue

            for channel, status, detail in _deliver(subject, body):
                for r in rows:
                    _log_attempt(session, floor, r.id, channel, status, subject, detail)
                summary[status] += 1
            # Later floors' rate limits must see this floor's alerts.
            session.flush()
        session.commit()
    return summary


def send_test_alert() -> list[dict]:
    subject = "[GridSentry] Test alert"
    body = "This is a test message from the GridSentry alert dispatcher."
    outcomes = _deliver(subject, body)
    with session_scope() as session:
        for channel, status, detail in outcomes:
            # Floor 0 and no anomaly: test alerts don't count towards the rate limits.
            _log_attempt(session, 0, None, channel, status, subject, detail)
        session.commit()
    return [{"channel": c, "status": st, "detail": d} for c, st, d in outcomes]


def list_alerts(limit: int = 50) -> list[dict]:
    with session_scope() as session:
        rows = (
            session.execute(select(AlertLog).order_by(AlertLog.created_at.desc(), AlertLog.id.desc()).limit(limit))
            .scalars()
            .all()
        )
    return [
        {
            "id": r.id,
            "floor": r.floor,
            "anomaly_id": r.anomaly_id,
            "channel": r.channel,
            "status": r.status,
            "subject": r.subject,
            "detail": r.detail,
            "created_at": r.created_at.isoformat(),
        }
        for r in rows
    ]
