from __future__ import annotations

import structlog

from job_bot.models import Job, SubmissionResult
from job_bot.submitter.base import BaseSubmitter
from job_bot.utils.rate_limiter import get_limiter
from job_bot.browser import is_captcha_page

log = structlog.get_logger()


class LinkedInSubmitter(BaseSubmitter):
    platform = "linkedin"

    def submit(self, job: Job, cover_letter: str) -> SubmissionResult:
        limiter = get_limiter("linkedin")
        page = self.context.new_page()

        try:
            page.goto(job.url, timeout=30000)
            limiter.wait()

            if is_captcha_page(page):
                return SubmissionResult(success=False, error_detail="CAPTCHA detected")

            # LinkedIn Easy Apply button
            easy_apply_btn = page.locator("button.jobs-apply-button:has-text('Easy Apply')").first
            if not easy_apply_btn.is_visible():
                return SubmissionResult(success=False, error_detail="No Easy Apply button — may require external apply")

            easy_apply_btn.click()
            limiter.action_wait()

            # Step through the Easy Apply modal
            for step in range(15):
                if is_captcha_page(page):
                    return SubmissionResult(success=False, error_detail="CAPTCHA in Easy Apply modal")

                # Cover letter field (appears on some steps)
                cl_field = page.locator("textarea[id*='cover-letter'], textarea[placeholder*='cover letter']").first
                if cl_field.is_visible():
                    cl_field.fill(cover_letter[:3000])
                    limiter.action_wait()

                # Phone field
                phone_field = page.locator("input[id*='phoneNumber'], input[name*='phone']").first
                if phone_field.is_visible() and not phone_field.input_value():
                    phone_field.fill(self.applicant.get("phone", ""))
                    limiter.action_wait()

                # Detect submission confirmation
                if page.query_selector(".jobs-easy-apply-modal--success, h2:has-text('Application submitted')"):
                    log.info("linkedin_applied", job_url=job.url)
                    return SubmissionResult(success=True)

                if self.dry_run:
                    log.info("linkedin_dry_run", job_url=job.url, step=step)
                    # Close modal
                    close_btn = page.locator("button[aria-label='Dismiss']").first
                    if close_btn.is_visible():
                        close_btn.click()
                    return SubmissionResult(success=True, confirmation_id="DRY_RUN")

                # Next / Review / Submit button
                next_btn = page.locator(
                    "button:has-text('Next'), button:has-text('Review'), button:has-text('Submit application')"
                ).last
                if next_btn.is_visible():
                    next_btn.click()
                    limiter.wait()
                else:
                    break

            return SubmissionResult(success=False, error_detail="Easy Apply modal exhausted without confirmation")

        except Exception as e:
            log.error("linkedin_submit_failed", job_url=job.url, error=str(e))
            return SubmissionResult(success=False, error_detail=str(e))
        finally:
            page.close()
