from __future__ import annotations

import json
import re
from dataclasses import dataclass

import structlog

from job_bot.ai.client import chat
from job_bot.models import Job

log = structlog.get_logger()

_SYSTEM = """You evaluate job listings for fit against a candidate's criteria.
Return ONLY valid JSON with this exact shape:
{"score": <float 0.0-10.0>, "reason": "<one sentence>", "dealbreakers": ["<list of strings, may be empty>"]}
No markdown, no explanation outside the JSON."""


@dataclass
class MatchResult:
    score: float
    reason: str
    dealbreakers: list[str]


def score_job(job: Job, criteria: dict, model: str, max_tokens: int = 256, temperature: float = 0.1) -> MatchResult:
    criteria_block = json.dumps(criteria, indent=2)
    job_block = f"Title: {job.title}\nCompany: {job.company}\nLocation: {job.location}\n\n{job.description[:3000]}"

    messages = [
        {
            "role": "user",
            "content": [
                {
                    "type": "text",
                    "text": f"<criteria>\n{criteria_block}\n</criteria>",
                    "cache_control": {"type": "ephemeral"},
                },
                {
                    "type": "text",
                    "text": f"<job>\n{job_block}\n</job>\n\nScore this job for the candidate.",
                },
            ],
        }
    ]

    raw = chat(model=model, messages=messages, max_tokens=max_tokens, temperature=temperature, system=_SYSTEM)
    return _parse_result(raw, job)


def _parse_result(raw: str, job: Job) -> MatchResult:
    try:
        data = json.loads(raw)
        return MatchResult(
            score=float(data["score"]),
            reason=str(data.get("reason", "")),
            dealbreakers=list(data.get("dealbreakers", [])),
        )
    except (json.JSONDecodeError, KeyError, ValueError):
        log.warning("matcher_parse_failed", raw=raw[:200], job_url=job.url)
        # Attempt to extract score from malformed response
        match = re.search(r'"score"\s*:\s*([\d.]+)', raw)
        score = float(match.group(1)) if match else 0.0
        return MatchResult(score=score, reason="parse error", dealbreakers=[])
