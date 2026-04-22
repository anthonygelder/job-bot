from __future__ import annotations

import structlog

from job_bot.models import Job, SubmissionResult
from job_bot.submitter.base import BaseSubmitter
from job_bot.utils.rate_limiter import get_limiter
from job_bot.browser import is_captcha_page

log = structlog.get_logger()

_FIELD_MAP = {
    "first_name": ["first_name", "first-name", "firstName"],
    "last_name": ["last_name", "last-name", "lastName"],
    "email": ["email"],
    "phone": ["phone", "phone_number", "phoneNumber"],
    "resume": ["resume", "resume_text", "attachments"],
    "cover_letter": ["cover_letter", "cover-letter"],
    "linkedin": ["linkedin_profile", "linkedin_url"],
    "website": ["website", "portfolio"],
}


class GreenhouseSubmitter(BaseSubmitter):
    platform = "greenhouse"

    def submit(self, job: Job, cover_letter: str) -> SubmissionResult:
        limiter = get_limiter("greenhouse")
        page = self.context.new_page()

        try:
            page.goto(job.url, timeout=30000)
            limiter.wait()

            if is_captcha_page(page):
                return SubmissionResult(success=False, error_detail="CAPTCHA detected")

            # Fill standard Greenhouse fields
            app = self.applicant
            self._fill_by_name_variants(page, _FIELD_MAP["first_name"], app.get("first_name", ""))
            self._fill_by_name_variants(page, _FIELD_MAP["last_name"], app.get("last_name", ""))
            self._fill_by_name_variants(page, _FIELD_MAP["email"], app.get("email", ""))
            self._fill_by_name_variants(page, _FIELD_MAP["phone"], app.get("phone", ""))
            self._fill_by_name_variants(page, _FIELD_MAP["linkedin"], app.get("linkedin_url", ""))
            self._fill_by_name_variants(page, _FIELD_MAP["website"], app.get("portfolio_url", ""))
            self._fill_by_name_variants(page, _FIELD_MAP["cover_letter"], cover_letter)

            resume_path = app.get("resume_pdf_path", "")
            if resume_path:
                self._upload_by_name_variants(page, _FIELD_MAP["resume"], resume_path)

            if self.dry_run:
                log.info("greenhouse_dry_run", job_url=job.url)
                return SubmissionResult(success=True, confirmation_id="DRY_RUN")

            submit_btn = page.locator("input[type='submit'], button[type='submit']").last
            submit_btn.scroll_into_view_if_needed()
            limiter.action_wait()
            submit_btn.click()
            limiter.wait()

            # Confirmation detection
            if "thank" in page.url.lower() or page.query_selector(".confirmation, #confirmation"):
                log.info("greenhouse_applied", job_url=job.url)
                return SubmissionResult(success=True)
            return SubmissionResult(success=False, error_detail="No confirmation detected after submit")

        except Exception as e:
            log.error("greenhouse_submit_failed", job_url=job.url, error=str(e))
            return SubmissionResult(success=False, error_detail=str(e))
        finally:
            page.close()

    def _fill_by_name_variants(self, page, variants: list[str], value: str) -> None:
        if not value:
            return
        for name in variants:
            selector = f"input[name='{name}'], textarea[name='{name}']"
            if self._fill_text(page, selector, value):
                return

    def _upload_by_name_variants(self, page, variants: list[str], file_path: str) -> None:
        for name in variants:
            selector = f"input[type='file'][name='{name}'], input[type='file'][id='{name}']"
            if self._upload_file(page, selector, file_path):
                return
