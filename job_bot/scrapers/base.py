from __future__ import annotations

from abc import ABC, abstractmethod

from playwright.sync_api import BrowserContext

from job_bot.models import Job


class BaseScraper(ABC):
    platform: str = ""

    def __init__(self, context: BrowserContext):
        self.context = context

    @abstractmethod
    def discover(self, terms: list[str], locations: list[str], max_results: int = 50) -> list[Job]:
        """Return raw job listings without applying or filtering."""
        ...
