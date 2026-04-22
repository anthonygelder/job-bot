from __future__ import annotations

import httpx
import structlog

from job_bot.models import Job
from job_bot.scrapers.base import BaseScraper
from job_bot.utils.rate_limiter import get_limiter

log = structlog.get_logger()

_POSTINGS_API = "https://api.lever.co/v0/postings/{company}?mode=json"


class LeverScraper(BaseScraper):
    platform = "lever"

    def __init__(self, context, target_companies: list[str] | None = None):
        super().__init__(context)
        self.target_companies = target_companies or []

    def discover(self, terms: list[str], locations: list[str], max_results: int = 50) -> list[Job]:
        jobs: list[Job] = []
        limiter = get_limiter("lever", page_delay_min=3, page_delay_max=8)

        for company_slug in self.target_companies:
            try:
                response = httpx.get(_POSTINGS_API.format(company=company_slug), timeout=15)
                response.raise_for_status()
                listings = response.json()
            except Exception as e:
                log.warning("lever_fetch_failed", company=company_slug, error=str(e))
                limiter.wait()
                continue

            for listing in listings[:max_results]:
                title = listing.get("text", "")
                if not self._matches_terms(title, terms):
                    continue
                loc_list = listing.get("categories", {}).get("location", "")
                desc_parts = listing.get("descriptionPlain", "") or listing.get("description", "")
                url = listing.get("hostedUrl", "")
                if not url:
                    continue
                jobs.append(Job(
                    url=url,
                    platform=self.platform,
                    company=company_slug,
                    title=title,
                    location=loc_list,
                    description=desc_parts[:5000],
                ))
            limiter.wait()

        log.info("lever_discovered", count=len(jobs))
        return jobs

    def _matches_terms(self, title: str, terms: list[str]) -> bool:
        if not terms:
            return True
        title_lower = title.lower()
        return any(t.lower() in title_lower for t in terms)
