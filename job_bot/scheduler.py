from __future__ import annotations

from datetime import datetime
from pathlib import Path

import structlog

from job_bot.config import Settings
from job_bot.db import get_connection
from job_bot.models import Job
from job_bot.utils.dedup import url_fingerprint, content_fingerprint
from job_bot.utils.rate_limiter import get_limiter
from job_bot import ai

log = structlog.get_logger()


def _insert_job(conn, job: Job) -> int | None:
    ufp = url_fingerprint(job.url)
    cfp = content_fingerprint(job.company, job.title)
    existing = conn.execute(
        "SELECT id FROM jobs WHERE url_fingerprint=? OR content_fingerprint=?", (ufp, cfp)
    ).fetchone()
    if existing:
        return None
    conn.execute(
        """INSERT INTO jobs (url, url_fingerprint, content_fingerprint, platform, company, title, location, remote, description, posted_at)
           VALUES (?,?,?,?,?,?,?,?,?,?)""",
        (job.url, ufp, cfp, job.platform, job.company, job.title, job.location, int(job.remote), job.description, job.posted_at),
    )
    row = conn.execute("SELECT last_insert_rowid()").fetchone()
    return row[0]


def discover_and_apply(settings: Settings, db_path: Path, browser_context) -> None:
    from job_bot.scrapers.greenhouse import GreenhouseScraper
    from job_bot.scrapers.lever import LeverScraper
    from job_bot.scrapers.indeed import IndeedScraper
    from job_bot.scrapers.linkedin import LinkedInScraper
    from job_bot.scrapers.generic import GenericScraper
    from job_bot.submitter.greenhouse import GreenhouseSubmitter
    from job_bot.submitter.lever import LeverSubmitter
    from job_bot.submitter.indeed import IndeedSubmitter
    from job_bot.submitter.linkedin import LinkedInSubmitter
    from job_bot.submitter.generic import GenericSubmitter
    from job_bot.ai import matcher as ai_matcher
    from job_bot.ai import cover_letter as ai_cover

    cfg = settings
    applicant = cfg.applicant.model_dump()
    terms = cfg.search.terms
    locations = cfg.search.locations
    max_per_platform = cfg.search.max_results_per_platform

    # --- DISCOVERY ---
    scrapers = []
    if cfg.platforms.greenhouse.enabled:
        scrapers.append(GreenhouseScraper(browser_context, cfg.platforms.greenhouse.target_companies))
    if cfg.platforms.lever.enabled:
        scrapers.append(LeverScraper(browser_context, cfg.platforms.lever.target_companies))
    if cfg.platforms.indeed.enabled:
        scrapers.append(IndeedScraper(browser_context))
    if cfg.platforms.linkedin.enabled:
        scrapers.append(LinkedInScraper(browser_context, cfg.platforms.linkedin.easy_apply_only))
    if cfg.platforms.generic.enabled:
        scrapers.append(GenericScraper(browser_context, cfg.platforms.generic.target_urls))

    new_job_ids: list[int] = []
    for scraper in scrapers:
        jobs = scraper.discover(terms, locations, max_per_platform)
        with get_connection(db_path) as conn:
            for job in jobs:
                job_id = _insert_job(conn, job)
                if job_id:
                    new_job_ids.append(job_id)

    log.info("discovery_done", new_jobs=len(new_job_ids))

    # --- FILTERING ---
    criteria = cfg.criteria.model_dump()
    with get_connection(db_path) as conn:
        discovered = conn.execute("SELECT * FROM jobs WHERE status='discovered'").fetchall()

    daily_cap = cfg.criteria.max_applications_per_day
    queued_count = 0

    for row in discovered:
        if queued_count >= daily_cap:
            break
        job = Job(
            id=row["id"], url=row["url"], platform=row["platform"],
            company=row["company"], title=row["title"], location=row["location"] or "",
            description=row["description"] or "",
        )
        try:
            result = ai_matcher.score_job(job, criteria, model=cfg.claude.model_haiku,
                                          max_tokens=cfg.claude.max_tokens_match,
                                          temperature=cfg.claude.temperature_match)
            with get_connection(db_path) as conn:
                conn.execute(
                    "INSERT INTO filter_decisions (job_id, score, reason) VALUES (?,?,?)",
                    (job.id, result.score, result.reason),
                )
                status = "queued" if result.score >= cfg.criteria.min_relevance_score else "filtered_out"
                conn.execute("UPDATE jobs SET status=? WHERE id=?", (status, job.id))
            if status == "queued":
                queued_count += 1
        except Exception as e:
            log.error("filter_failed", job_id=job.id, error=str(e))

    log.info("filtering_done", queued=queued_count)

    # --- COVER LETTER GENERATION ---
    resume_txt_path = Path(cfg.applicant.resume_txt_path)
    resume_text = resume_txt_path.read_text() if resume_txt_path.exists() else ""

    with get_connection(db_path) as conn:
        queued = conn.execute("SELECT * FROM jobs WHERE status='queued'").fetchall()

    for row in queued:
        job = Job(id=row["id"], url=row["url"], platform=row["platform"],
                  company=row["company"], title=row["title"], location=row["location"] or "",
                  description=row["description"] or "")
        try:
            letter = ai_cover.generate(job, resume_text, model=cfg.claude.model_sonnet,
                                       max_tokens=cfg.claude.max_tokens_cover_letter,
                                       temperature=cfg.claude.temperature_cover_letter)
            with get_connection(db_path) as conn:
                conn.execute(
                    "INSERT INTO applications (job_id, cover_letter) VALUES (?,?)", (job.id, letter)
                )
                conn.execute("UPDATE jobs SET status='applying' WHERE id=?", (job.id,))
        except Exception as e:
            log.error("cover_letter_failed", job_id=job.id, error=str(e))

    # --- SUBMISSION ---
    submitters = {
        "greenhouse": GreenhouseSubmitter(browser_context, applicant, cfg.dry_run),
        "lever": LeverSubmitter(browser_context, applicant, cfg.dry_run),
        "indeed": IndeedSubmitter(browser_context, applicant, cfg.dry_run),
        "linkedin": LinkedInSubmitter(browser_context, applicant, cfg.dry_run),
        "generic": GenericSubmitter(browser_context, applicant, cfg.claude.model_haiku, dry_run=True),
    }

    with get_connection(db_path) as conn:
        applying = conn.execute(
            "SELECT j.*, a.id as app_id, a.cover_letter, a.attempt_count "
            "FROM jobs j JOIN applications a ON j.id=a.job_id WHERE j.status='applying'"
        ).fetchall()

    for row in applying:
        job = Job(id=row["id"], url=row["url"], platform=row["platform"],
                  company=row["company"], title=row["title"], location=row["location"] or "")
        submitter = submitters.get(job.platform)
        if not submitter:
            continue

        result = submitter.submit(job, row["cover_letter"] or "")
        submitted_at = datetime.utcnow().isoformat()

        with get_connection(db_path) as conn:
            conn.execute(
                "UPDATE applications SET success=?, submitted_at=?, error_detail=?, confirmation_id=? WHERE id=?",
                (int(result.success), submitted_at, result.error_detail, result.confirmation_id, row["app_id"]),
            )
            if result.success:
                conn.execute("UPDATE jobs SET status='applied' WHERE id=?", (job.id,))
            elif row["attempt_count"] < 3:
                conn.execute("UPDATE applications SET attempt_count=attempt_count+1 WHERE id=?", (row["app_id"],))
                conn.execute("UPDATE jobs SET status='queued' WHERE id=?", (job.id,))
            else:
                conn.execute("UPDATE jobs SET status='failed' WHERE id=?", (job.id,))

    log.info("submission_done")
