from __future__ import annotations

import json
import structlog

from job_bot.ai.client import chat
from job_bot.models import Job, SubmissionResult
from job_bot.submitter.base import BaseSubmitter
from job_bot.utils.rate_limiter import get_limiter
from job_bot.browser import is_captcha_page

log = structlog.get_logger()

_KNOWN_FIELDS = {
    "name": "full_name", "full_name": "full_name", "fullname": "full_name",
    "first_name": "first_name", "last_name": "last_name",
    "email": "email", "email_address": "email",
    "phone": "phone", "phone_number": "phone",
    "linkedin": "linkedin_url", "linkedin_profile": "linkedin_url",
    "github": "github_url", "website": "portfolio_url", "portfolio": "portfolio_url",
    "cover_letter": "cover_letter", "message": "cover_letter", "comments": "cover_letter",
}


class GenericSubmitter(BaseSubmitter):
    platform = "generic"

    def __init__(self, context, applicant: dict, haiku_model: str, dry_run: bool = True):
        super().__init__(context, applicant, dry_run)
        self.haiku_model = haiku_model
        # Generic submitter is dry_run=True by default for safety

    def submit(self, job: Job, cover_letter: str) -> SubmissionResult:
        limiter = get_limiter("generic")
        page = self.context.new_page()

        try:
            page.goto(job.url, timeout=30000)
            limiter.wait()

            if is_captcha_page(page):
                return SubmissionResult(success=False, error_detail="CAPTCHA detected")

            fields = page.locator("input:not([type='hidden']):not([type='submit']), textarea, select")
            applicant_with_cl = {**self.applicant, "cover_letter": cover_letter}

            for i in range(fields.count()):
                field = fields.nth(i)
                try:
                    name = (field.get_attribute("name") or "").lower()
                    label = self._get_label(page, field)
                    key = _KNOWN_FIELDS.get(name) or _KNOWN_FIELDS.get(label.lower())

                    if key is None and label:
                        key = self._ask_claude_for_field(label, self.haiku_model)

                    if key and key in applicant_with_cl:
                        value = applicant_with_cl[key]
                        input_type = field.get_attribute("type") or "text"
                        if input_type == "file":
                            if key == "resume_pdf_path":
                                self._upload_file(page, f"input[name='{name}']", value)
                        else:
                            field.fill(str(value))
                        limiter.action_wait()
                except Exception:
                    continue

            if self.dry_run:
                log.info("generic_dry_run", job_url=job.url)
                return SubmissionResult(success=True, confirmation_id="DRY_RUN")

            submit_btn = page.locator("button[type='submit'], input[type='submit']").last
            submit_btn.scroll_into_view_if_needed()
            limiter.action_wait()
            submit_btn.click()
            limiter.wait()
            return SubmissionResult(success=True)

        except Exception as e:
            log.error("generic_submit_failed", job_url=job.url, error=str(e))
            return SubmissionResult(success=False, error_detail=str(e))
        finally:
            page.close()

    def _get_label(self, page, field) -> str:
        try:
            field_id = field.get_attribute("id")
            if field_id:
                label_el = page.locator(f"label[for='{field_id}']").first
                if label_el.is_visible():
                    return label_el.inner_text().strip()
        except Exception:
            pass
        return field.get_attribute("placeholder") or field.get_attribute("aria-label") or ""

    def _ask_claude_for_field(self, label: str, model: str) -> str | None:
        prompt = (
            f"Given this form field label: '{label}'\n"
            "Return the single best matching key from this list, or 'unknown':\n"
            "full_name, first_name, last_name, email, phone, linkedin_url, github_url, portfolio_url, cover_letter\n"
            "Return ONLY the key, nothing else."
        )
        try:
            result = chat(model=model, messages=[{"role": "user", "content": prompt}], max_tokens=20, temperature=0.0)
            key = result.strip().lower()
            return key if key != "unknown" else None
        except Exception:
            return None
