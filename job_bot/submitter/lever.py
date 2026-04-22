from __future__ import annotations

import structlog

from job_bot.models import Job, SubmissionResult
from job_bot.submitter.base import BaseSubmitter
from job_bot.utils.rate_limiter import get_limiter
from job_bot.browser import is_captcha_page

log = structlog.get_logger()


class LeverSubmitter(BaseSubmitter):
    platform = "lever"

    def submit(self, job: Job, cover_letter: str) -> SubmissionResult:
        limiter = get_limiter("lever")
        page = self.context.new_page()

        try:
            # Navigate to apply page (Lever appends /apply to the posting URL)
            apply_url = job.url.rstrip("/") + "/apply"
            page.goto(apply_url, timeout=30000)
            limiter.wait()

            if is_captcha_page(page):
                return SubmissionResult(success=False, error_detail="CAPTCHA detected")

            app = self.applicant
            self._fill_text(page, "input[name='name']", app.get("full_name", ""))
            self._fill_text(page, "input[name='email']", app.get("email", ""))
            self._fill_text(page, "input[name='phone']", app.get("phone", ""))
            self._fill_text(page, "input[name='org']", "")
            self._fill_text(page, "input[name='urls[LinkedIn]']", app.get("linkedin_url", ""))
            self._fill_text(page, "input[name='urls[Portfolio]']", app.get("portfolio_url", ""))
            self._fill_text(page, "textarea[name='comments']", cover_letter)

            resume_path = app.get("resume_pdf_path", "")
            if resume_path:
                self._upload_file(page, "input[type='file']", resume_path)
                limiter.action_wait()

            if self.dry_run:
                log.info("lever_dry_run", job_url=job.url)
                return SubmissionResult(success=True, confirmation_id="DRY_RUN")

            submit_btn = page.locator("button[type='submit'], input[type='submit']").last
            submit_btn.scroll_into_view_if_needed()
            limiter.action_wait()
            submit_btn.click()
            limiter.wait()

            if "thanks" in page.url.lower() or page.query_selector(".thanks, .confirmation"):
                log.info("lever_applied", job_url=job.url)
                return SubmissionResult(success=True)
            return SubmissionResult(success=False, error_detail="No confirmation detected")

        except Exception as e:
            log.error("lever_submit_failed", job_url=job.url, error=str(e))
            return SubmissionResult(success=False, error_detail=str(e))
        finally:
            page.close()
