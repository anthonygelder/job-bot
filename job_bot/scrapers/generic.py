from __future__ import annotations

import structlog
from bs4 import BeautifulSoup

from job_bot.models import Job
from job_bot.scrapers.base import BaseScraper
from job_bot.utils.rate_limiter import get_limiter

log = structlog.get_logger()

_JOB_LINK_PATTERNS = ["/jobs/", "/careers/", "/positions/", "/openings/", "/apply/"]


class GenericScraper(BaseScraper):
    platform = "generic"

    def __init__(self, context, target_urls: list[str] | None = None):
        super().__init__(context)
        self.target_urls = target_urls or []

    def discover(self, terms: list[str], locations: list[str], max_results: int = 50) -> list[Job]:
        jobs: list[Job] = []
        limiter = get_limiter("generic", page_delay_min=3, page_delay_max=8)
        page = self.context.new_page()

        try:
            for base_url in self.target_urls:
                try:
                    page.goto(base_url, timeout=30000)
                    limiter.wait()
                    html = page.content()
                    parsed = self._parse_career_page(html, base_url, terms, max_results - len(jobs))
                    jobs.extend(parsed)
                except Exception as e:
                    log.warning("generic_scrape_failed", url=base_url, error=str(e))
                if len(jobs) >= max_results:
                    break
        finally:
            page.close()

        log.info("generic_discovered", count=len(jobs))
        return jobs

    def _parse_career_page(self, html: str, base_url: str, terms: list[str], limit: int) -> list[Job]:
        soup = BeautifulSoup(html, "lxml")
        from urllib.parse import urljoin, urlparse
        domain = urlparse(base_url)
        company = domain.netloc.replace("www.", "").split(".")[0].title()

        results = []
        seen_urls: set[str] = set()

        for a in soup.find_all("a", href=True):
            href = a["href"]
            full_url = urljoin(base_url, href)
            if full_url in seen_urls:
                continue
            if not any(p in href for p in _JOB_LINK_PATTERNS):
                continue
            title = a.get_text(strip=True)
            if not title or len(title) < 5:
                continue
            if terms and not any(t.lower() in title.lower() for t in terms):
                continue
            seen_urls.add(full_url)
            results.append(Job(url=full_url, platform=self.platform, company=company, title=title))
            if len(results) >= limit:
                break

        return results
