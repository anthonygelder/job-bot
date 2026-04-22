import json
import pytest
from unittest.mock import patch, MagicMock

from job_bot.ai.matcher import score_job, _parse_result, MatchResult
from job_bot.models import Job


def make_job(**kwargs):
    defaults = dict(url="https://example.com/job/1", platform="greenhouse", company="Acme", title="Engineer", description="We need Python skills.")
    return Job(**{**defaults, **kwargs})


VALID_JSON = json.dumps({"score": 8.0, "reason": "Strong Python match", "dealbreakers": []})
LOW_SCORE_JSON = json.dumps({"score": 3.5, "reason": "Missing required skills", "dealbreakers": ["no AWS", "no Kubernetes"]})
MALFORMED = '{"score": 7.2, reason: "oops missing quotes"}'


class TestParseResult:
    def test_valid_response(self):
        result = _parse_result(VALID_JSON, make_job())
        assert result.score == 8.0
        assert result.reason == "Strong Python match"
        assert result.dealbreakers == []

    def test_low_score_with_dealbreakers(self):
        result = _parse_result(LOW_SCORE_JSON, make_job())
        assert result.score == 3.5
        assert len(result.dealbreakers) == 2

    def test_malformed_falls_back_gracefully(self):
        result = _parse_result(MALFORMED, make_job())
        assert isinstance(result.score, float)
        assert result.reason == "parse error"

    def test_empty_response_returns_zero(self):
        result = _parse_result("", make_job())
        assert result.score == 0.0


class TestScoreJob:
    def test_calls_chat_and_parses(self):
        with patch("job_bot.ai.matcher.chat", return_value=VALID_JSON) as mock_chat:
            criteria = {"required_skills": ["Python"]}
            result = score_job(make_job(), criteria, model="claude-haiku-4-5")
        assert result.score == 8.0
        mock_chat.assert_called_once()

    def test_passes_criteria_in_messages(self):
        with patch("job_bot.ai.matcher.chat", return_value=VALID_JSON) as mock_chat:
            criteria = {"required_skills": ["Go", "Rust"]}
            score_job(make_job(), criteria, model="claude-haiku-4-5")
        messages = mock_chat.call_args.kwargs["messages"]
        first_content = messages[0]["content"][0]["text"]
        assert "Go" in first_content
        assert "Rust" in first_content

    def test_truncates_long_description(self):
        long_desc = "x" * 10000
        job = make_job(description=long_desc)
        with patch("job_bot.ai.matcher.chat", return_value=VALID_JSON) as mock_chat:
            score_job(job, {}, model="claude-haiku-4-5")
        messages = mock_chat.call_args.kwargs["messages"]
        job_content = messages[0]["content"][1]["text"]
        assert len(job_content) < 5000
