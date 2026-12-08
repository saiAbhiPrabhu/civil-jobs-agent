import json
from datetime import datetime, timedelta, timezone

from civiljobs.config import load_firms, load_settings
from civiljobs.refresh import build_plan, refresh, rotating_slice

NOW = datetime(2026, 12, 8, 7, 17, tzinfo=timezone.utc)


def test_plan_has_role_terms_and_rotating_firms():
    settings, firms = load_settings(), load_firms()
    plan = build_plan(settings, firms, "hourly", NOW)
    roles = [p for p in plan if p.origin == "role"]
    sweeps = [p for p in plan if p.origin.startswith("firm:")]
    assert len(roles) == len(settings.role_terms) * len(settings.locations)
    assert len(sweeps) == settings.modes["hourly"].firms_per_run
    assert all(p.hours_old == settings.modes["hourly"].hours_old for p in roles)
    # next hour sweeps different firms
    nxt = build_plan(settings, firms, "hourly", NOW + timedelta(hours=1))
    assert {p.term for p in sweeps} != {p.term for p in nxt if p.origin.startswith("firm:")}


def test_rotation_covers_every_firm():
    firms = [f for f in load_firms() if f.sweep]
    seen = set()
    for h in range(0, 48):
        seen |= {f.name for f in rotating_slice(firms, 6, NOW + timedelta(hours=h))}
    assert seen == {f.name for f in firms}


def test_refresh_filters_dedupes_and_writes(tmp_path, fake_scraper):
    summary = refresh(mode="hourly", feed_dir=tmp_path, scrape_fn=fake_scraper, now=NOW, log=None)
    feed = json.loads((tmp_path / "jobs.json").read_text())
    titles = {(j["company"], j["title"]) for j in feed["jobs"]}

    assert ("Kimley-Horn and Associates, Inc.", "Civil Engineering Intern - Summer 2027") in titles
    assert ("Walter P Moore", "Structural Engineer I") in titles
    assert ("City of Rockville", "Civil Engineer II - Public Works") in titles
    assert ("Kiewit", "Project Engineer") in titles
    assert ("Small Local Engineering LLC", "Water Resources Engineer (EIT)") in titles
    # noise removed
    assert not any(t == "Software Engineer" for _, t in titles)
    assert not any("Civil Rights" in t for _, t in titles)
    assert ("Acme Biotech", "Project Engineer") not in titles
    assert ("Boeing", "Structural Engineer - Aircraft") not in titles

    # Indeed + LinkedIn copies of the Kimley-Horn job merged into one record with both sources
    kh = [j for j in feed["jobs"] if j["target_firm"] == "Kimley-Horn"]
    assert len(kh) == 1 and set(kh[0]["sources"]) == {"indeed", "linkedin"}
    assert kh[0]["level"] == "intern" and kh[0]["season"] == "Summer 2027"
    assert kh[0]["salary"] == "$22–$27/hr"
    assert kh[0]["apply_url"] == "https://careers.kimley-horn.com/1"

    assert summary["new_jobs"] == len(feed["jobs"]) == 6
    for name in ("new.json", "status.json", "jobs.csv", "README.md"):
        assert (tmp_path / name).is_file()
    readme = (tmp_path / "README.md").read_text()
    assert "Internships" in readme and "Kimley-Horn" in readme


def test_second_run_keeps_first_seen_and_prunes(tmp_path, fake_scraper):
    refresh(mode="hourly", feed_dir=tmp_path, scrape_fn=fake_scraper, now=NOW, log=None)
    later = NOW + timedelta(hours=3)
    from tests.conftest import FakeScraper, SAMPLE

    s2 = refresh(mode="hourly", feed_dir=tmp_path, scrape_fn=FakeScraper(SAMPLE[:3]), now=later, log=None)
    feed = json.loads((tmp_path / "jobs.json").read_text())
    kh = next(j for j in feed["jobs"] if j["target_firm"] == "Kimley-Horn")
    assert kh["first_seen"].startswith("2026-12-08T07:17")
    assert kh["last_seen"].startswith("2026-12-08T10:17")
    assert s2["new_jobs"] == 0

    much_later = NOW + timedelta(days=30)
    s3 = refresh(mode="hourly", feed_dir=tmp_path, scrape_fn=FakeScraper([]), now=much_later, log=None)
    assert s3["pruned"] == 6 and s3["total_jobs"] == 0


def test_errors_are_reported_not_fatal(tmp_path):
    from tests.conftest import FakeScraper

    fs = FakeScraper(fail_terms={"civil engineer"}, site_errors={"linkedin": "429"})
    summary = refresh(mode="hourly", feed_dir=tmp_path, scrape_fn=fs, now=NOW, log=None)
    assert summary["errors_by_site"]
    assert (tmp_path / "jobs.json").is_file()
