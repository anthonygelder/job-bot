from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional


@dataclass
class Job:
    url: str
    platform: str  # 'linkedin'|'indeed'|'greenhouse'|'lever'|'generic'
    company: str
    title: str
    location: str = ""
    remote: bool = False
    description: str = ""
    posted_at: Optional[str] = None
    # set after DB insert
    id: Optional[int] = None
    status: str = "discovered"
    url_fingerprint: str = ""
    content_fingerprint: str = ""


@dataclass
class FilterDecision:
    job_id: int
    score: float
    reason: str
    decided_at: str = field(default_factory=lambda: datetime.utcnow().isoformat())


@dataclass
class Application:
    job_id: int
    cover_letter: str = ""
    submitted_at: Optional[str] = None
    success: Optional[bool] = None
    error_detail: str = ""
    confirmation_id: str = ""
    attempt_count: int = 1
    id: Optional[int] = None


@dataclass
class SubmissionResult:
    success: bool
    confirmation_id: str = ""
    error_detail: str = ""
