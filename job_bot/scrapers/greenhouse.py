from __future__ import annotations

import httpx
import structlog
from bs4 import BeautifulSoup

from job_bot.models import Job
from job_bot.scrapers.base import BaseScraper
from job_bot.utils.rate_limiter import get_limiter

log = structlog.get_logger()

# Greenhouse board API endpoint — public, no auth required
_BOARD_API = "https://boards-api.greenhouse.io/v1/boards/{company}/jobs?content=true"


class GreenhouseScraper(BaseScraper):
    platform = "greenhouse"

    def __init__(self, context, target_companies: list[str] | None = None):
        super().__init__(context)
        self.target_companies = target_companies or []

    def discover(self, terms: list[str], locations: list[str], max_results: int = 50) -> list[Job]:
        jobs: list[Job] = []
        limiter = get_limiter("greenhouse", page_delay_min=3, page_delay_max=8)

        for company_slug in self.target_companies:
            try:
                response = httpx.get(_BOARD_API.format(company=company_slug), timeout=15)
                response.raise_for_status()
                data = response.json()
            except Exception as e:
                log.warning("greenhouse_fetch_failed", company=company_slug, error=str(e))
                limiter.wait()
                continue

            for listing in data.get("jobs", [])[:max_results]:
                title = listing.get("title", "")
                if not self._matches_terms(title, terms):
                    continue
                loc = listing.get("location", {}).get("name", "")
                desc_html = listing.get("content", "")
                desc = BeautifulSoup(desc_html, "lxml").get_text(" ") if desc_html else ""
                url = listing.get("absolute_url", "")
                if not url:
                    continue
                jobs.append(Job(
                    url=url,
                    platform=self.platform,
                    company=listing.get("company", {}).get("name", company_slug),
                    title=title,
                    location=loc,
                    description=desc,
                ))
            limiter.wait()

        log.info("greenhouse_discovered", count=len(jobs))
        return jobs

    def _matches_terms(self, title: str, terms: list[str]) -> bool:
        if not terms:
            return True
        title_lower = title.lower()
        return any(t.lower() in title_lower for t in terms)
