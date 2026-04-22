import pytest
from unittest.mock import patch

from job_bot.ai.cover_letter import generate
from job_bot.models import Job


def make_job(**kwargs):
    defaults = dict(url="https://example.com/job/1", platform="greenhouse", company="Acme", title="Senior Engineer", description="We need a Python expert.", location="Remote")
    return Job(**{**defaults, **kwargs})


SAMPLE_LETTER = "As a software engineer with ten years of Python experience, I bring..."
SAMPLE_RESUME = "Jane Smith\nSenior Engineer\nSkills: Python, AWS, Kubernetes"


class TestGenerate:
    def test_returns_string(self):
        with patch("job_bot.ai.cover_letter.chat", return_value=SAMPLE_LETTER):
            result = generate(make_job(), SAMPLE_RESUME, model="claude-sonnet-4-6")
        assert isinstance(result, str)
        assert len(result) > 0

    def test_resume_in_first_content_block(self):
        with patch("job_bot.ai.cover_letter.chat", return_value=SAMPLE_LETTER) as mock_chat:
            generate(make_job(), SAMPLE_RESUME, model="claude-sonnet-4-6")
        messages = mock_chat.call_args.kwargs["messages"]
        first_block = messages[0]["content"][0]["text"]
        assert "Jane Smith" in first_block

    def test_resume_block_has_cache_control(self):
        with patch("job_bot.ai.cover_letter.chat", return_value=SAMPLE_LETTER) as mock_chat:
            generate(make_job(), SAMPLE_RESUME, model="claude-sonnet-4-6")
        messages = mock_chat.call_args.kwargs["messages"]
        resume_block = messages[0]["content"][0]
        assert resume_block.get("cache_control") == {"type": "ephemeral"}

    def test_job_description_truncated(self):
        long_desc = "y" * 10000
        job = make_job(description=long_desc)
        with patch("job_bot.ai.cover_letter.chat", return_value=SAMPLE_LETTER) as mock_chat:
            generate(job, SAMPLE_RESUME, model="claude-sonnet-4-6")
        messages = mock_chat.call_args.kwargs["messages"]
        job_block = messages[0]["content"][2]["text"]
        assert len(job_block) < 6000

    def test_job_company_in_prompt(self):
        with patch("job_bot.ai.cover_letter.chat", return_value=SAMPLE_LETTER) as mock_chat:
            generate(make_job(company="SpecialCo"), SAMPLE_RESUME, model="claude-sonnet-4-6")
        messages = mock_chat.call_args.kwargs["messages"]
        job_block = messages[0]["content"][2]["text"]
        assert "SpecialCo" in job_block
