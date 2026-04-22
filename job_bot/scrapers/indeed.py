from __future__ import annotations

import structlog
from bs4 import BeautifulSoup
from playwright.sync_api import BrowserContext

from job_bot.models import Job
from job_bot.scrapers.base import BaseScraper
from job_bot.utils.rate_limiter import get_limiter
from job_bot.browser import is_captcha_page

log = structlog.get_logger()

_BASE_URL = "https://www.indeed.com/jobs?q={query}&l={location}&sort=date"


class IndeedScraper(BaseScraper):
    platform = "indeed"

    def discover(self, terms: list[str], locations: list[str], max_results: int = 50) -> list[Job]:
        jobs: list[Job] = []
        limiter = get_limiter("indeed", page_delay_min=5, page_delay_max=15)
        page = self.context.new_page()

        try:
            for term in terms:
                for location in locations:
                    url = _BASE_URL.format(
                        query=term.replace(" ", "+"),
                        location=location.replace(" ", "+").replace(",", "%2C"),
                    )
                    page.goto(url, timeout=30000)
                    limiter.wait()

                    if is_captcha_page(page):
                        log.warning("indeed_captcha_detected")
                        if limiter.record_captcha():
                            log.error("indeed_circuit_breaker_tripped")
                            return jobs
                        continue

                    jobs.extend(self._parse_listings(page.content(), max_results - len(jobs)))
                    if len(jobs) >= max_results:
                        break
                if len(jobs) >= max_results:
                    break
        finally:
            page.close()

        log.info("indeed_discovered", count=len(jobs))
        return jobs

    def _parse_listings(self, html: str, limit: int) -> list[Job]:
        soup = BeautifulSoup(html, "lxml")
        results = []
        cards = soup.select("div.job_seen_beacon, div[data-testid='jobCard']")
        for card in cards[:limit]:
            try:
                title_el = card.select_one("h2.jobTitle a, [data-testid='job-title'] a")
                company_el = card.select_one("[data-testid='company-name'], .companyName")
                location_el = card.select_one("[data-testid='text-location'], .companyLocation")
                link_el = card.select_one("h2.jobTitle a[href], a[data-jk]")
                if not title_el or not link_el:
                    continue
                href = link_el.get("href", "")
                if href.startswith("/"):
                    href = "https://www.indeed.com" + href
                results.append(Job(
                    url=href,
                    platform=self.platform,
                    company=company_el.get_text(strip=True) if company_el else "",
                    title=title_el.get_text(strip=True),
                    location=location_el.get_text(strip=True) if location_el else "",
                ))
            except Exception as e:
                log.debug("indeed_card_parse_error", error=str(e))
        return results
