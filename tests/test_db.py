import pytest
from job_bot.db import init_schema, get_connection
from job_bot.utils.dedup import url_fingerprint, content_fingerprint


def insert_job(conn, url="https://example.com/job/1", company="Acme", title="Engineer", platform="greenhouse"):
    ufp = url_fingerprint(url)
    cfp = content_fingerprint(company, title)
    conn.execute(
        """INSERT INTO jobs (url, url_fingerprint, content_fingerprint, platform, company, title)
           VALUES (?, ?, ?, ?, ?, ?)""",
        (url, ufp, cfp, platform, company, title),
    )
    return conn.execute("SELECT last_insert_rowid()").fetchone()[0]


class TestSchema:
    def test_all_tables_created(self, tmp_db):
        with get_connection(tmp_db) as conn:
            tables = {row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
        assert {"jobs", "filter_decisions", "applications", "digest_log"}.issubset(tables)

    def test_jobs_default_status(self, tmp_db):
        with get_connection(tmp_db) as conn:
            job_id = insert_job(conn)
            row = conn.execute("SELECT status FROM jobs WHERE id=?", (job_id,)).fetchone()
        assert row["status"] == "discovered"

    def test_invalid_status_rejected(self, tmp_db):
        with pytest.raises(Exception):
            with get_connection(tmp_db) as conn:
                conn.execute(
                    "INSERT INTO jobs (url, url_fingerprint, platform, company, title, status) VALUES (?,?,?,?,?,?)",
                    ("https://x.com/1", "fp1", "linkedin", "Co", "Job", "invalid_status"),
                )

    def test_duplicate_url_rejected(self, tmp_db):
        with pytest.raises(Exception):
            with get_connection(tmp_db) as conn:
                insert_job(conn, url="https://example.com/job/1")
                insert_job(conn, url="https://example.com/job/1")

    def test_filter_decision_references_job(self, tmp_db):
        with get_connection(tmp_db) as conn:
            job_id = insert_job(conn)
            conn.execute(
                "INSERT INTO filter_decisions (job_id, score, reason) VALUES (?,?,?)",
                (job_id, 7.5, "Good match"),
            )
            row = conn.execute("SELECT score FROM filter_decisions WHERE job_id=?", (job_id,)).fetchone()
        assert row["score"] == 7.5

    def test_status_update(self, tmp_db):
        with get_connection(tmp_db) as conn:
            job_id = insert_job(conn)
            conn.execute("UPDATE jobs SET status='queued' WHERE id=?", (job_id,))
            row = conn.execute("SELECT status FROM jobs WHERE id=?", (job_id,)).fetchone()
        assert row["status"] == "queued"
