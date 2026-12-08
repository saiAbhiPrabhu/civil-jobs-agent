"""Shared fixtures: a fake `scrape_jobs` that returns JobSpy-shaped DataFrames (no network)."""

from __future__ import annotations

from datetime import date, datetime, timezone

import pandas as pd
import pytest
from jobspy.model import JobPost

COLUMNS = list(JobPost.model_fields)


def _row(**kw):
    base = {c: None for c in COLUMNS}
    base.update(kw)
    return base


SAMPLE = [
    _row(id="in-001", site="indeed", title="Civil Engineering Intern - Summer 2027", company="Kimley-Horn and Associates, Inc.",
         location="Baltimore, MD, US", job_url="https://www.indeed.com/viewjob?jk=001", job_url_direct="https://careers.kimley-horn.com/1",
         date_posted=date(2026, 12, 7), job_type="internship", interval="hourly", min_amount=22.0, max_amount=27.0,
         description="Support site civil design using AutoCAD Civil 3D. Pursuing a BS in Civil Engineering."),
    # Same posting on LinkedIn -> should dedupe into the Indeed one.
    _row(id="li-9001", site="linkedin", title="Civil Engineering Intern - Summer 2027", company="Kimley-Horn",
         location="Baltimore, MD", job_url="https://www.linkedin.com/jobs/view/9001", date_posted=date(2026, 12, 7)),
    _row(id="in-002", site="indeed", title="Structural Engineer I", company="Walter P Moore",
         location="Houston, TX, US", job_url="https://www.indeed.com/viewjob?jk=002", date_posted=date(2026, 12, 6),
         interval="yearly", min_amount=72000.0, max_amount=85000.0, description="EIT required. Steel and concrete design."),
    _row(id="in-003", site="indeed", title="Software Engineer", company="AECOM", location="Remote, US",
         job_url="https://www.indeed.com/viewjob?jk=003", description="Python developer"),
    _row(id="in-004", site="indeed", title="Civil Rights Investigator", company="State of Maryland",
         location="Annapolis, MD, US", job_url="https://www.indeed.com/viewjob?jk=004"),
    _row(id="in-005", site="indeed", title="Civil Engineer II - Public Works", company="City of Rockville",
         location="Rockville, MD, US", job_url="https://www.indeed.com/viewjob?jk=005", description="Professional Engineer license preferred."),
    _row(id="li-006", site="linkedin", title="Project Engineer", company="Kiewit", location="Omaha, NE",
         job_url="https://www.linkedin.com/jobs/view/006", date_posted=date(2026, 12, 7)),
    _row(id="li-007", site="linkedin", title="Project Engineer", company="Acme Biotech", location="Boston, MA",
         job_url="https://www.linkedin.com/jobs/view/007"),
    _row(id="in-008", site="indeed", title="Senior Transportation Engineer", company="HNTB Corporation", location="Arlington, VA, US",
         job_url="https://www.indeed.com/viewjob?jk=008"),
    _row(id="in-009", site="indeed", title="Water Resources Engineer (EIT)", company="Small Local Engineering LLC",
         location="Richmond, VA, US", job_url="https://www.indeed.com/viewjob?jk=009", description="0-2 years experience. HEC-RAS."),
    _row(id="in-010", site="indeed", title="Structural Engineer - Aircraft", company="Boeing", location="Everett, WA, US",
         job_url="https://www.indeed.com/viewjob?jk=010"),
]


class FakeScraper:
    """Callable with jobspy.scrape_jobs' signature; records calls."""

    def __init__(self, rows=None, fail_terms=(), site_errors=None):
        self.rows = rows if rows is not None else SAMPLE
        self.calls = []
        self.fail_terms = set(fail_terms)
        self.site_errors = site_errors or {}

    def __call__(self, **kwargs):
        self.calls.append(kwargs)
        if kwargs.get("search_term") in self.fail_terms:
            raise RuntimeError("429 Too Many Requests")
        # Only the first call returns data so we can check dedupe/merge cleanly.
        rows = self.rows if len(self.calls) == 1 else []
        df = pd.DataFrame(rows, columns=COLUMNS)
        df.attrs = {"errors": dict(self.site_errors), "warnings": {}}
        return df


@pytest.fixture
def fake_scraper():
    return FakeScraper()


@pytest.fixture(autouse=True)
def _no_pause(monkeypatch):
    monkeypatch.setattr("time.sleep", lambda *_: None)


@pytest.fixture
def feed(tmp_path, fake_scraper):
    """A feed built from SAMPLE and installed as the active index for tools/servers."""
    from civiljobs.refresh import refresh
    from civiljobs.service import JobIndex, set_index

    refresh(mode="hourly", feed_dir=tmp_path, scrape_fn=fake_scraper, now=datetime.now(timezone.utc), log=None)
    set_index(JobIndex(feed_path=tmp_path / "jobs.json"))
    yield tmp_path
    set_index(None)
