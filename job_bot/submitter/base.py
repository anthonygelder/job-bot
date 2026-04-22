from __future__ import annotations

from abc import ABC, abstractmethod

from playwright.sync_api import BrowserContext

from job_bot.models import Job, SubmissionResult


class BaseSubmitter(ABC):
    platform: str = ""

    def __init__(self, context: BrowserContext, applicant: dict, dry_run: bool = False):
        self.context = context
        self.applicant = applicant
        self.dry_run = dry_run

    @abstractmethod
    def submit(self, job: Job, cover_letter: str) -> SubmissionResult:
        ...

    def _fill_text(self, page, selector: str, value: str) -> bool:
        try:
            locator = page.locator(selector).first
            locator.scroll_into_view_if_needed()
            locator.click()
            locator.fill(value)
            return True
        except Exception:
            return False

    def _upload_file(self, page, selector: str, file_path: str) -> bool:
        try:
            page.locator(selector).first.set_input_files(file_path)
            return True
        except Exception:
            return False
