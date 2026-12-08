from datetime import datetime, timezone

from civiljobs.refresh import refresh
from civiljobs.service import JobIndex


def test_index_queries(tmp_path, fake_scraper, monkeypatch):
    refresh(mode="hourly", feed_dir=tmp_path, scrape_fn=fake_scraper, now=datetime.now(timezone.utc), log=None)
    idx = JobIndex(feed_path=tmp_path / "jobs.json")

    md = idx.search(location="MD")
    assert {j["company"] for j in md["jobs"]} == {"Kimley-Horn and Associates, Inc.", "City of Rockville"}
    assert idx.search(location="Maryland")["total_matches"] == 2
    assert idx.search(levels=["intern"])["total_matches"] == 1
    assert idx.search(levels=["entry"], disciplines=["structural"])["jobs"][0]["company"] == "Walter P Moore"
    assert idx.search(target_firms_only=True)["total_matches"] == 4  # KH, WPM, Kiewit, HNTB
    assert idx.search(employer_types=["public_agency"])["total_matches"] == 1
    assert idx.search(query="hec-ras")["total_matches"] == 1
    assert idx.search(company="kimley")["total_matches"] == 1
    assert idx.search(season="summer 2027")["total_matches"] == 1
    assert idx.new_jobs(hours=1)["total_matches"] == 6

    page = idx.search(limit=2)
    assert page["returned"] == 2 and page["next_offset"] == 2

    jid = md["jobs"][0]["id"]
    full = idx.get_job(jid)
    assert full["found"] and full["job"]["description_snippet"] is not None
    assert idx.get_job("nope")["found"] is False

    firms = idx.list_target_firms(hiring_only=True)
    assert {f["name"] for f in firms["firms"]} == {"Kimley-Horn", "Walter P Moore", "Kiewit", "HNTB"}
    hiring = idx.hiring_companies()
    assert hiring["count"] == 6
    st = idx.status()
    assert st["total_jobs"] == 6 and st["by_level"]["intern"] == 1
