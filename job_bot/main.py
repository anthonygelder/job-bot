from __future__ import annotations

from pathlib import Path

import click
import structlog
from apscheduler.schedulers.blocking import BlockingScheduler
from apscheduler.triggers.cron import CronTrigger
from apscheduler.triggers.interval import IntervalTrigger
from rich.console import Console

from job_bot.config import load_settings
from job_bot.db import init_schema
from job_bot.utils.secrets import require_secret

log = structlog.get_logger()
console = Console()

_DB_PATH = Path(__file__).parent.parent / "data" / "job_bot.db"


def setup_credentials(settings) -> None:
    require_secret("smtp_password", f"SMTP password for {settings.digest.smtp_username}")
    if settings.platforms.linkedin.enabled:
        require_secret("linkedin_password", "LinkedIn password (stored in OS keychain)")
    if settings.platforms.indeed.enabled:
        require_secret("indeed_password", "Indeed password (stored in OS keychain)")


@click.command()
@click.option("--dry-run", is_flag=True, default=False, help="Discover and filter only; do not submit applications.")
@click.option("--platform", default=None, help="Run only this platform (greenhouse, lever, indeed, linkedin, generic).")
@click.option("--setup", is_flag=True, default=False, help="Prompt for credentials and exit.")
@click.option("--once", is_flag=True, default=False, help="Run discover_and_apply once then exit.")
@click.option("--send-digest", "send_digest_now", is_flag=True, default=False, help="Send digest email immediately and exit.")
@click.option("--config", "config_path", default="config/config.yaml", show_default=True)
def cli(dry_run, platform, setup, once, send_digest_now, config_path):
    settings = load_settings(Path(config_path), dry_run=dry_run)
    init_schema(_DB_PATH)

    if setup:
        setup_credentials(settings)
        console.print("[green]Credentials saved.[/green]")
        return

    if send_digest_now:
        from job_bot.digest import send_digest
        send_digest(
            settings.digest.smtp_host,
            settings.digest.smtp_port,
            settings.digest.smtp_username,
            settings.digest.recipient_email,
            _DB_PATH,
        )
        return

    from job_bot.browser import browser_context
    from job_bot.scheduler import discover_and_apply

    browser_cfg = settings.browser

    def run_cycle():
        with browser_context(
            headless=browser_cfg.headless,
            user_data_dir=browser_cfg.user_data_dir,
            slow_mo_ms=browser_cfg.slow_mo_ms,
            viewport_width=browser_cfg.viewport_width,
            viewport_height=browser_cfg.viewport_height,
        ) as ctx:
            discover_and_apply(settings, _DB_PATH, ctx)

    if once:
        console.print("[blue]Running single cycle...[/blue]")
        run_cycle()
        return

    sched_cfg = settings.schedule
    scheduler = BlockingScheduler(timezone=sched_cfg.timezone)

    scheduler.add_job(
        run_cycle,
        trigger=IntervalTrigger(hours=sched_cfg.discover_interval_hours),
        id="discover_and_apply",
        replace_existing=True,
    )

    if settings.digest.enabled:
        digest_hour, digest_minute = (int(x) for x in sched_cfg.digest_time.split(":"))

        def send_digest_job():
            from job_bot.digest import send_digest
            send_digest(
                settings.digest.smtp_host,
                settings.digest.smtp_port,
                settings.digest.smtp_username,
                settings.digest.recipient_email,
                _DB_PATH,
            )

        scheduler.add_job(
            send_digest_job,
            trigger=CronTrigger(hour=digest_hour, minute=digest_minute),
            id="send_digest",
            replace_existing=True,
        )

    console.print(f"[green]Job bot started.[/green] Interval: {sched_cfg.discover_interval_hours}h, digest: {sched_cfg.digest_time}")
    if dry_run:
        console.print("[yellow]DRY RUN — no applications will be submitted.[/yellow]")

    # Run one cycle immediately on startup
    run_cycle()
    scheduler.start()


if __name__ == "__main__":
    cli()
