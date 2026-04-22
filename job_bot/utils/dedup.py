from __future__ import annotations

import hashlib
import re
from urllib.parse import urlparse, urlencode, parse_qsl


# Query params that are canonical job identifiers (must be kept)
_CANONICAL_PARAMS = {"jk", "jobid", "job_id", "gh_jid", "lever_origin"}


def normalize_url(url: str) -> str:
    parsed = urlparse(url.strip().lower())
    kept = {k: v for k, v in parse_qsl(parsed.query) if k in _CANONICAL_PARAMS}
    query = urlencode(sorted(kept.items()))
    normalized = parsed._replace(query=query, fragment="").geturl()
    return normalized.rstrip("/")


def url_fingerprint(url: str) -> str:
    return hashlib.sha256(normalize_url(url).encode()).hexdigest()


def _slugify(text: str) -> str:
    text = text.lower().strip()
    text = re.sub(r"[^a-z0-9]+", "-", text)
    return text.strip("-")


def content_fingerprint(company: str, title: str) -> str:
    key = f"{_slugify(company)}::{_slugify(title)}"
    return hashlib.sha256(key.encode()).hexdigest()
