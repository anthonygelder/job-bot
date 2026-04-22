from __future__ import annotations

import structlog

from job_bot.ai.client import chat
from job_bot.models import Job

log = structlog.get_logger()

_STYLE_INSTRUCTIONS = """Write a cover letter for the candidate. Rules:
- First person, professional but not stiff
- 3-4 paragraphs, under 400 words
- Never start with "I am excited to apply" or similar clichés
- Mirror the tone of the job description (startup = casual, enterprise = formal)
- Highlight the 2-3 most relevant skills from the resume for this specific role
- End with a clear call-to-action sentence
- Output ONLY the cover letter text, no subject line, no "Dear Hiring Manager" opener unless appropriate
"""


def generate(job: Job, resume_text: str, model: str, max_tokens: int = 1024, temperature: float = 0.7) -> str:
    messages = [
        {
            "role": "user",
            "content": [
                {
                    "type": "text",
                    "text": f"<resume>\n{resume_text}\n</resume>",
                    "cache_control": {"type": "ephemeral"},
                },
                {
                    "type": "text",
                    "text": _STYLE_INSTRUCTIONS,
                    "cache_control": {"type": "ephemeral"},
                },
                {
                    "type": "text",
                    "text": (
                        f"<job>\n"
                        f"Title: {job.title}\n"
                        f"Company: {job.company}\n"
                        f"Location: {job.location}\n\n"
                        f"{job.description[:4000]}\n"
                        f"</job>\n\n"
                        f"Write the cover letter."
                    ),
                },
            ],
        }
    ]

    letter = chat(model=model, messages=messages, max_tokens=max_tokens, temperature=temperature)
    log.info("cover_letter_generated", job_url=job.url, length=len(letter))
    return letter
