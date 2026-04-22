from __future__ import annotations

import smtplib
from datetime import date, timedelta
from email.mime.text import MIMEText
from pathlib import Path

import structlog

from job_bot.db import get_connection
from job_bot.utils.secrets import get_secret

log = structlog.get_logger()


def _query_last_24h(db_path: Path) -> dict:
    yesterday = (date.today() - timedelta(days=1)).isoformat()
    with get_connection(db_path) as conn:
        applied = conn.execute(
            "SELECT j.title, j.company, j.url FROM applications a JOIN jobs j ON a.job_id=j.id "
            "WHERE a.success=1 AND date(a.submitted_at) >= ?",
            (yesterday,),
        ).fetchall()
        filtered = conn.execute(
            "SELECT j.title, j.company, f.reason FROM filter_decisions f JOIN jobs j ON f.job_id=j.id "
            "WHERE date(f.decided_at) >= ? AND f.score < 6.5",
            (yesterday,),
        ).fetchall()
        failed = conn.execute(
            "SELECT j.title, j.company, a.error_detail FROM applications a JOIN jobs j ON a.job_id=j.id "
            "WHERE a.success=0 AND date(a.submitted_at) >= ?",
            (yesterday,),
        ).fetchall()
    return {"applied": applied, "filtered": filtered, "failed": failed}


def build_email(data: dict, recipient: str) -> MIMEText:
    applied = data["applied"]
    filtered = data["filtered"]
    failed = data["failed"]

    lines = [
        f"Job Bot Digest — {date.today().isoformat()}",
        "=" * 50,
        f"\nApplications submitted: {len(applied)}",
    ]
    for row in applied:
        lines.append(f"  ✓ {row['title']} @ {row['company']}")
        lines.append(f"    {row['url']}")

    lines.append(f"\nJobs filtered out: {len(filtered)}")
    for row in filtered[:10]:
        lines.append(f"  ✗ {row['title']} @ {row['company']} — {row['reason']}")
    if len(filtered) > 10:
        lines.append(f"  … and {len(filtered) - 10} more")

    if failed:
        lines.append(f"\nFailed submissions: {len(failed)}")
        for row in failed:
            lines.append(f"  ! {row['title']} @ {row['company']}: {row['error_detail']}")

    body = "\n".join(lines)
    msg = MIMEText(body)
    msg["Subject"] = f"Job Bot: {len(applied)} applied, {len(filtered)} filtered — {date.today().isoformat()}"
    msg["From"] = recipient
    msg["To"] = recipient
    return msg


def send_digest(smtp_host: str, smtp_port: int, smtp_username: str, recipient: str, db_path: Path) -> None:
    data = _query_last_24h(db_path)
    msg = build_email(data, recipient)

    password = get_secret("smtp_password")
    if not password:
        log.error("smtp_password_not_set")
        return

    try:
        with smtplib.SMTP(smtp_host, smtp_port) as server:
            server.ehlo()
            server.starttls()
            server.login(smtp_username, password)
            server.send_message(msg)
        log.info("digest_sent", applied=len(data["applied"]), filtered=len(data["filtered"]))

        today = date.today().isoformat()
        with get_connection(db_path) as conn:
            conn.execute(
                "INSERT OR IGNORE INTO digest_log (date_covered, jobs_applied, jobs_filtered, errors) VALUES (?,?,?,?)",
                (today, len(data["applied"]), len(data["filtered"]), len(data["failed"])),
            )
    except Exception as e:
        log.error("digest_send_failed", error=str(e))
