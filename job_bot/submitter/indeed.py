from __future__ import annotations

import structlog

from job_bot.models import Job, SubmissionResult
from job_bot.submitter.base import BaseSubmitter
from job_bot.utils.rate_limiter import get_limiter
from job_bot.browser import is_captcha_page

log = structlog.get_logger()


class IndeedSubmitter(BaseSubmitter):
    platform = "indeed"

    def submit(self, job: Job, cover_letter: str) -> SubmissionResult:
        limiter = get_limiter("indeed")
        page = self.context.new_page()

        try:
            page.goto(job.url, timeout=30000)
            limiter.wait()

            if is_captcha_page(page):
                return SubmissionResult(success=False, error_detail="CAPTCHA detected")

            # Click "Apply now" to start the Indeed apply flow
            apply_btn = page.locator("button:has-text('Apply now'), a:has-text('Apply now')").first
            if not apply_btn.is_visible():
                return SubmissionResult(success=False, error_detail="No 'Apply now' button found")

            apply_btn.click()
            limiter.wait()

            # Indeed multi-step apply — handle each step
            for step in range(10):
                if is_captcha_page(page):
                    return SubmissionResult(success=False, error_detail="CAPTCHA during apply flow")

                # Resume upload step
                resume_input = page.locator("input[type='file']").first
                if resume_input.is_visible():
                    self._upload_file(page, "input[type='file']", self.applicant.get("resume_pdf_path", ""))
                    limiter.action_wait()

                # Cover letter textarea
                cl_area = page.locator("textarea[name*='cover'], textarea[id*='cover']").first
                if cl_area.is_visible():
                    cl_area.fill(cover_letter[:5000])
                    limiter.action_wait()

                # Check for confirmation
                if "application" in page.url and ("submitted" in page.url or "thank" in page.url):
                    log.info("indeed_applied", job_url=job.url)
                    return SubmissionResult(success=True)

                if self.dry_run:
                    log.info("indeed_dry_run", job_url=job.url, step=step)
                    return SubmissionResult(success=True, confirmation_id="DRY_RUN")

                # Click Continue/Next/Submit
                next_btn = page.locator(
                    "button:has-text('Continue'), button:has-text('Next'), button[type='submit']"
                ).last
                if next_btn.is_visible():
                    next_btn.click()
                    limiter.wait()
                else:
                    break

            return SubmissionResult(success=False, error_detail="Apply flow exhausted without confirmation")

        except Exception as e:
            log.error("indeed_submit_failed", job_url=job.url, error=str(e))
            return SubmissionResult(success=False, error_detail=str(e))
        finally:
            page.close()
