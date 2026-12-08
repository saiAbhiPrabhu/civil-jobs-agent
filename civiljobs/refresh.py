"""The hourly/daily refresh: plan searches -> scrape -> classify -> merge into the feed -> write files."""

from __future__ import annotations

import json
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable

from . import render
from .config import Firm, Settings, load_firms, load_settings
from .firms import FirmMatcher
from .scraper import ScrapeFn, SearchSpec, build_job, now_utc_iso, run_searches

FEED_VERSION = 1


def _parse_iso(s: str | None) -> datetime | None:
    if not s:
        return None
    try:
        return datetime.fromisoformat(s.replace("Z", "+00:00"))
    except ValueError:
        return None


def rotating_slice(items: list[Firm], per_run: int, now: datetime, period_hours: int = 1) -> list[Firm]:
    """Deterministic rotation: each run takes the next `per_run` firms, wrapping around."""
    if not items or per_run <= 0:
        return []
    per_run = min(per_run, len(items))
    tick = int(now.timestamp() // (3600 * period_hours))
    start = (tick * per_run) % len(items)
    return [items[(start + i) % len(items)] for i in range(per_run)]


def build_plan(settings: Settings, firms: list[Firm], mode: str, now: datetime) -> list[SearchSpec]:
    if mode not in settings.modes:
        raise ValueError(f"Unknown mode {mode!r}; choose from {sorted(settings.modes)}")
    m = settings.modes[mode]
    plan: list[SearchSpec] = []
    for location in settings.locations:
        for term in settings.role_terms:
            plan.append(
                SearchSpec(
                    term=term,
                    location=location,
                    sites=settings.sites,
                    hours_old=m.hours_old,
                    results_wanted=m.results_wanted,
                    country_indeed=settings.country_indeed,
                    origin="role",
                )
            )
    sweepable = [f for f in firms if f.sweep]
    period = 24 if mode == "deep" else 1
    for firm in rotating_slice(sweepable, m.firms_per_run, now, period_hours=period):
        plan.append(
            SearchSpec(
                term=firm.search_term,
                location=settings.locations[0] if settings.locations else None,
                sites=settings.sites,
                hours_old=m.firm_hours_old,
                results_wanted=m.firm_results_wanted,
                country_indeed=settings.country_indeed,
                origin=f"firm:{firm.name}",
            )
        )
    return plan


def load_feed(feed_dir: Path) -> dict[str, Any]:
    path = feed_dir / "jobs.json"
    if path.is_file():
        return json.loads(path.read_text())
    return {"version": FEED_VERSION, "generated_at": None, "jobs": []}


def _merge_into(existing: dict[str, dict], by_key: dict[str, str], job: dict) -> bool:
    """Merge one job into the index. Returns True if it is brand new."""
    hit_id = job["id"] if job["id"] in existing else by_key.get(job["dedupe_key"])
    if hit_id is None:
        existing[job["id"]] = job
        by_key[job["dedupe_key"]] = job["id"]
        return True
    old = existing[hit_id]
    old["last_seen"] = job["last_seen"]
    for listy in ("sources", "found_by"):
        old[listy] = sorted(set(old.get(listy) or []) | set(job.get(listy) or []))
    for k in ("date_posted", "salary", "apply_url", "description_snippet", "season", "company_url"):
        if not old.get(k) and job.get(k):
            old[k] = job[k]
    # Re-classify with the latest rules (cheap, keeps old rows consistent after edits).
    for k in ("level", "disciplines", "employer_type", "target_firm", "firm_category", "relevance"):
        old[k] = job[k]
    return False


def refresh(
    mode: str = "hourly",
    feed_dir: str | Path = "feed",
    scrape_fn: ScrapeFn | None = None,
    now: datetime | None = None,
    settings: Settings | None = None,
    firms: list[Firm] | None = None,
    dry_run: bool = False,
    log: Callable[[str], None] | None = print,
) -> dict[str, Any]:
    started = time.time()
    now = now or datetime.now(timezone.utc)
    now_iso = now.replace(microsecond=0).isoformat().replace("+00:00", "Z")
    settings = settings or load_settings()
    firms = firms if firms is not None else load_firms()
    matcher = FirmMatcher(firms)
    feed_dir = Path(feed_dir)

    plan = build_plan(settings, firms, mode, now)
    if log:
        log(f"[plan] mode={mode} searches={len(plan)} sites={settings.sites}")
    result = run_searches(plan, scrape_fn=scrape_fn, pause_seconds=settings.pause_seconds, log=log)

    scraped, kept, dropped = 0, [], 0
    for row in result.rows:
        scraped += 1
        job = build_job(row, matcher, now_iso, settings.description_chars)
        origin = row.get("_origin", "")
        # Firm sweeps search by company name, so only keep rows that really are that firm (or another target).
        if origin.startswith("firm:") and job["target_firm"] is None:
            dropped += 1
            continue
        if job["relevance"] < settings.min_relevance or not job["title"]:
            dropped += 1
            continue
        kept.append(job)

    feed = load_feed(feed_dir)
    index: dict[str, dict] = {j["id"]: j for j in feed.get("jobs", [])}
    by_key = {j["dedupe_key"]: j["id"] for j in index.values() if j.get("dedupe_key")}
    new_ids = []
    for job in kept:
        if _merge_into(index, by_key, job):
            new_ids.append(job["id"])

    cutoff = now - timedelta(days=settings.retention_days)
    pruned = 0
    for jid in list(index):
        first = _parse_iso(index[jid].get("first_seen"))
        if first and first < cutoff:
            del index[jid]
            pruned += 1

    jobs = sorted(index.values(), key=lambda j: (j.get("first_seen") or "", j.get("date_posted") or ""), reverse=True)
    new_jobs = [index[i] for i in new_ids if i in index]

    site_errors: dict[str, int] = {}
    for err in result.errors:
        site_errors[err["site"]] = site_errors.get(err["site"], 0) + 1

    summary = {
        "mode": mode,
        "ran_at": now_iso,
        "duration_seconds": round(time.time() - started, 1),
        "searches": result.calls,
        "rows_scraped": scraped,
        "rows_kept": len(kept),
        "rows_dropped": dropped,
        "new_jobs": len(new_jobs),
        "pruned": pruned,
        "total_jobs": len(jobs),
        "errors_by_site": site_errors,
        "sample_errors": result.errors[:5],
    }
    if dry_run:
        summary["dry_run"] = True
        return summary

    feed_dir.mkdir(parents=True, exist_ok=True)
    feed_out = {"version": FEED_VERSION, "generated_at": now_iso, "last_run": summary, "count": len(jobs), "jobs": jobs}
    (feed_dir / "jobs.json").write_text(json.dumps(feed_out, indent=1, ensure_ascii=False))
    (feed_dir / "new.json").write_text(
        json.dumps({"generated_at": now_iso, "count": len(new_jobs), "jobs": new_jobs}, indent=1, ensure_ascii=False)
    )
    (feed_dir / "status.json").write_text(json.dumps(summary, indent=1))
    render.write_csv(jobs, feed_dir / "jobs.csv")
    (feed_dir / "README.md").write_text(render.readme(jobs, summary, settings.readme_rows_per_section))
    if log:
        log(f"[done] new={len(new_jobs)} total={len(jobs)} pruned={pruned} errors={site_errors or 'none'}")
    return summary
