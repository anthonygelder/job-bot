from __future__ import annotations

import os
from pathlib import Path
from typing import Optional

import yaml
from pydantic import BaseModel, Field
from dotenv import load_dotenv

load_dotenv()

_CONFIG_PATH = Path(__file__).parent.parent / "config" / "config.yaml"


class SearchConfig(BaseModel):
    terms: list[str]
    locations: list[str]
    remote_only: bool = False
    max_results_per_platform: int = 50


class CriteriaConfig(BaseModel):
    min_relevance_score: float = 6.5
    required_skills: list[str] = Field(default_factory=list)
    preferred_skills: list[str] = Field(default_factory=list)
    exclude_companies: list[str] = Field(default_factory=list)
    exclude_keywords: list[str] = Field(default_factory=list)
    seniority: list[str] = Field(default_factory=list)
    min_salary_usd: Optional[int] = None
    max_applications_per_day: int = 20


class LinkedInPlatform(BaseModel):
    enabled: bool = True
    easy_apply_only: bool = True


class IndeedPlatform(BaseModel):
    enabled: bool = True


class GreenhousePlatform(BaseModel):
    enabled: bool = True
    target_companies: list[str] = Field(default_factory=list)


class LeverPlatform(BaseModel):
    enabled: bool = True
    target_companies: list[str] = Field(default_factory=list)


class GenericPlatform(BaseModel):
    enabled: bool = False
    target_urls: list[str] = Field(default_factory=list)


class PlatformsConfig(BaseModel):
    linkedin: LinkedInPlatform = Field(default_factory=LinkedInPlatform)
    indeed: IndeedPlatform = Field(default_factory=IndeedPlatform)
    greenhouse: GreenhousePlatform = Field(default_factory=GreenhousePlatform)
    lever: LeverPlatform = Field(default_factory=LeverPlatform)
    generic: GenericPlatform = Field(default_factory=GenericPlatform)


class ScheduleConfig(BaseModel):
    discover_interval_hours: int = 6
    digest_time: str = "07:00"
    timezone: str = "America/Los_Angeles"


class ApplicantConfig(BaseModel):
    full_name: str
    email: str
    phone: str
    linkedin_url: str = ""
    github_url: str = ""
    portfolio_url: str = ""
    location: str = ""
    willing_to_relocate: bool = False
    work_authorization: str = "US Citizen"
    resume_pdf_path: str = "config/resume.pdf"
    resume_txt_path: str = "config/resume.txt"


class DigestConfig(BaseModel):
    enabled: bool = True
    recipient_email: str
    smtp_host: str = "smtp.gmail.com"
    smtp_port: int = 587
    smtp_username: str


class BrowserConfig(BaseModel):
    headless: bool = True
    user_data_dir: str = "data/browser_profile"
    slow_mo_ms: int = 150
    viewport_width: int = 1440
    viewport_height: int = 900


class PlatformRateLimit(BaseModel):
    page_delay_min: float = 3
    page_delay_max: float = 8


class RateLimitsConfig(BaseModel):
    linkedin: PlatformRateLimit = Field(default_factory=lambda: PlatformRateLimit(page_delay_min=8, page_delay_max=20))
    indeed: PlatformRateLimit = Field(default_factory=lambda: PlatformRateLimit(page_delay_min=5, page_delay_max=15))
    greenhouse: PlatformRateLimit = Field(default_factory=PlatformRateLimit)
    lever: PlatformRateLimit = Field(default_factory=PlatformRateLimit)


class ClaudeConfig(BaseModel):
    model_haiku: str = "claude-haiku-4-5"
    model_sonnet: str = "claude-sonnet-4-6"
    max_tokens_cover_letter: int = 1024
    max_tokens_match: int = 256
    temperature_cover_letter: float = 0.7
    temperature_match: float = 0.1


class Settings(BaseModel):
    search: SearchConfig
    criteria: CriteriaConfig = Field(default_factory=CriteriaConfig)
    platforms: PlatformsConfig = Field(default_factory=PlatformsConfig)
    schedule: ScheduleConfig = Field(default_factory=ScheduleConfig)
    applicant: ApplicantConfig
    digest: DigestConfig
    browser: BrowserConfig = Field(default_factory=BrowserConfig)
    rate_limits: RateLimitsConfig = Field(default_factory=RateLimitsConfig)
    claude: ClaudeConfig = Field(default_factory=ClaudeConfig)
    anthropic_api_key: str = Field(default_factory=lambda: os.environ["ANTHROPIC_API_KEY"])
    dry_run: bool = False


_settings: Optional[Settings] = None


def load_settings(config_path: Path = _CONFIG_PATH, dry_run: bool = False) -> Settings:
    global _settings
    with open(config_path) as f:
        data = yaml.safe_load(f)
    data["dry_run"] = dry_run
    _settings = Settings.model_validate(data)
    return _settings


def get_settings() -> Settings:
    if _settings is None:
        return load_settings()
    return _settings
