import pytest
from job_bot.utils.dedup import normalize_url, url_fingerprint, content_fingerprint


class TestNormalizeUrl:
    def test_strips_utm_params(self):
        url = "https://jobs.lever.co/company/abc?utm_source=linkedin&utm_medium=cpc"
        assert "utm_source" not in normalize_url(url)
        assert "utm_medium" not in normalize_url(url)

    def test_keeps_indeed_jk_param(self):
        url = "https://indeed.com/viewjob?jk=abc123&utm_source=foo"
        normalized = normalize_url(url)
        assert "jk=abc123" in normalized
        assert "utm_source" not in normalized

    def test_strips_trailing_slash(self):
        assert normalize_url("https://example.com/jobs/123/") == normalize_url("https://example.com/jobs/123")

    def test_case_insensitive(self):
        assert normalize_url("https://EXAMPLE.COM/Jobs") == normalize_url("https://example.com/jobs")

    def test_strips_fragment(self):
        url = "https://example.com/job#apply"
        assert "#" not in normalize_url(url)


class TestUrlFingerprint:
    def test_same_url_same_fingerprint(self):
        url = "https://example.com/job/123"
        assert url_fingerprint(url) == url_fingerprint(url)

    def test_different_urls_different_fingerprints(self):
        a = url_fingerprint("https://example.com/job/123")
        b = url_fingerprint("https://example.com/job/456")
        assert a != b

    def test_utm_stripped_matches(self):
        clean = "https://example.com/job/123"
        dirty = "https://example.com/job/123?utm_source=linkedin"
        assert url_fingerprint(clean) == url_fingerprint(dirty)

    def test_returns_64_char_hex(self):
        fp = url_fingerprint("https://example.com/job/1")
        assert len(fp) == 64
        assert all(c in "0123456789abcdef" for c in fp)


class TestContentFingerprint:
    def test_same_company_title_same_fingerprint(self):
        a = content_fingerprint("Acme Corp", "Senior Engineer")
        b = content_fingerprint("Acme Corp", "Senior Engineer")
        assert a == b

    def test_case_insensitive(self):
        a = content_fingerprint("Acme Corp", "Senior Engineer")
        b = content_fingerprint("ACME CORP", "SENIOR ENGINEER")
        assert a == b

    def test_different_companies_differ(self):
        a = content_fingerprint("Acme", "Engineer")
        b = content_fingerprint("Beta", "Engineer")
        assert a != b

    def test_different_titles_differ(self):
        a = content_fingerprint("Acme", "Senior Engineer")
        b = content_fingerprint("Acme", "Staff Engineer")
        assert a != b
