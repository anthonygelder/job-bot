from __future__ import annotations

import structlog
from bs4 import BeautifulSoup

from job_bot.models import Job
from job_bot.scrapers.base import BaseScraper
from job_bot.utils.rate_limiter import get_limiter
from job_bot.browser import is_captcha_page

log = structlog.get_logger()

_SEARCH_URL = "https://www.linkedin.com/jobs/search/?keywords={query}&location={location}&f_LF=f_AL&sortBy=DD"


class LinkedInScraper(BaseScraper):
    platform = "linkedin"

    def __init__(self, context, easy_apply_only: bool = True):
        super().__init__(context)
        self.easy_apply_only = easy_apply_only

    def discover(self, terms: list[str], locations: list[str], max_results: int = 50) -> list[Job]:
        jobs: list[Job] = []
        limiter = get_limiter("linkedin", page_delay_min=8, page_delay_max=20)
        page = self.context.new_page()

        try:
            for term in terms:
                for location in locations:
                    url = _SEARCH_URL.format(
                        query=term.replace(" ", "%20"),
                        location=location.replace(" ", "%20").replace(",", "%2C"),
                    )
                    page.goto(url, timeout=30000)
                    limiter.wait()

                    if is_captcha_page(page):
                        log.warning("linkedin_captcha_detected")
                        if limiter.record_captcha():
                            log.error("linkedin_circuit_breaker_tripped")
                            return jobs
                        continue

                    # Scroll to load more listings
                    for _ in range(3):
                        page.evaluate("window.scrollBy(0, 1000)")
                        limiter.action_wait()

                    jobs.extend(self._parse_listings(page.content(), max_results - len(jobs)))
                    if len(jobs) >= max_results:
                        break
                if len(jobs) >= max_results:
                    break
        finally:
            page.close()

        log.info("linkedin_discovered", count=len(jobs))
        return jobs

    def _parse_listings(self, html: str, limit: int) -> list[Job]:
        soup = BeautifulSoup(html, "lxml")
        results = []
        cards = soup.select("li.jobs-search__results-list > div, li[data-occludable-job-id]")
        for card in cards[:limit]:
            try:
                title_el = card.select_one("h3.base-search-card__title, .job-card-list__title")
                company_el = card.select_one("h4.base-search-card__subtitle, .job-card-container__company-name")
                location_el = card.select_one(".job-search-card__location, .job-card-container__metadata-item")
                link_el = card.select_one("a.base-card__full-link, a.job-card-container__link")
                if not title_el or not link_el:
                    continue
                href = link_el.get("href", "").split("?")[0]
                results.append(Job(
                    url=href,
                    platform=self.platform,
                    company=company_el.get_text(strip=True) if company_el else "",
                    title=title_el.get_text(strip=True),
                    location=location_el.get_text(strip=True) if location_el else "",
                ))
            except Exception as e:
                log.debug("linkedin_card_parse_error", error=str(e))
        return results
