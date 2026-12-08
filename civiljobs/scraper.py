"""Thin wrapper around jobspy.scrape_jobs plus row normalisation and classification."""

from __future__ import annotations

import hashlib
import math
import re
import time
from dataclasses import dataclass, field
from datetime import date, datetime, timezone
from typing import Any, Callable, Iterable

from . import classify
from .firms import FirmMatcher, normalize_company

ScrapeFn = Callable[..., Any]  # returns a pandas DataFrame like jobspy.scrape_jobs


@dataclass
class SearchSpec:
    term: str
    location: str | None
    sites: list[str]
    hours_old: int | None
    results_wanted: int
    country_indeed: str = "usa"
    job_type: str | None = None
    is_remote: bool = False
    origin: str = "role"  # "role" or "firm:<name>" or "live"


@dataclass
class ScrapeResult:
    rows: list[dict[str, Any]] = field(default_factory=list)
    errors: list[dict[str, str]] = field(default_factory=list)
    calls: int = 0


def _default_scrape_fn() -> ScrapeFn:
    from jobspy import scrape_jobs  # imported lazily so tests/servers start fast

    return scrape_jobs


def _clean(value: Any) -> Any:
    """Make a DataFrame cell JSON-friendly (NaN/NaT -> None, dates -> ISO strings)."""
    if value is None:
        return None
    if isinstance(value, (list, tuple)):
        return [_clean(v) for v in value]
    if isinstance(value, float) and math.isnan(value):
        return None
    if isinstance(value, datetime):
        return value.date().isoformat() if value.time() == datetime.min.time() else value.isoformat()
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, (str, int, bool, dict)):
        return value
    try:
        import pandas as pd

        if value is pd.NaT or (pd.api.types.is_scalar(value) and pd.isna(value)):
            return None
        if isinstance(value, pd.Timestamp):
            return _clean(value.to_pydatetime())
    except Exception:
        pass
    if hasattr(value, "item"):
        try:
            return _clean(value.item())
        except Exception:
            pass
    if hasattr(value, "value"):  # Enum
        return _clean(value.value)
    return str(value)


def run_searches(
    specs: Iterable[SearchSpec],
    scrape_fn: ScrapeFn | None = None,
    pause_seconds: float = 0,
    log: Callable[[str], None] | None = None,
) -> ScrapeResult:
    scrape_fn = scrape_fn or _default_scrape_fn()
    result = ScrapeResult()
    specs = list(specs)
    for i, spec in enumerate(specs):
        if i and pause_seconds:
            time.sleep(pause_seconds)
        result.calls += 1
        kwargs: dict[str, Any] = dict(
            site_name=spec.sites,
            search_term=spec.term,
            location=spec.location,
            results_wanted=spec.results_wanted,
            hours_old=spec.hours_old,
            country_indeed=spec.country_indeed,
            is_remote=spec.is_remote,
            verbose=0,
        )
        if spec.job_type:
            kwargs["job_type"] = spec.job_type
        try:
            df = scrape_fn(**kwargs)
        except Exception as exc:  # one bad search must not kill the run
            result.errors.append({"search": spec.term, "site": ",".join(spec.sites), "error": str(exc)[:300]})
            if log:
                log(f"[error] {spec.term!r}: {exc}")
            continue
        for site, err in (getattr(df, "attrs", {}) or {}).get("errors", {}).items():
            result.errors.append({"search": spec.term, "site": site, "error": str(err)[:300]})
        records = df.to_dict("records") if df is not None and len(df) else []
        for rec in records:
            row = {k: _clean(v) for k, v in rec.items()}
            row["_search_term"] = spec.term
            row["_origin"] = spec.origin
            result.rows.append(row)
        if log:
            log(f"[ok] {spec.origin} {spec.term!r} @ {spec.location}: {len(records)} rows")
    return result


def _norm_title(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", (s or "").lower()).strip()


def _city(location: str | None) -> str:
    return _norm_title((location or "").split(",")[0])


def _salary(row: dict[str, Any]) -> str | None:
    lo, hi = row.get("min_amount"), row.get("max_amount")
    if lo is None and hi is None:
        return None
    interval = (row.get("interval") or "").lower()
    unit = {"yearly": "/yr", "hourly": "/hr", "monthly": "/mo", "weekly": "/wk", "daily": "/day"}.get(interval, "")

    def fmt(x: Any) -> str:
        x = float(x)
        return f"${x/1000:.0f}k" if x >= 1000 else f"${x:,.2f}".rstrip("0").rstrip(".")

    if lo is not None and hi is not None and lo != hi:
        return f"{fmt(lo)}–{fmt(hi)}{unit}"
    return f"{fmt(lo if lo is not None else hi)}{unit}"


def build_job(
    row: dict[str, Any],
    matcher: FirmMatcher,
    now_iso: str,
    description_chars: int = 600,
) -> dict[str, Any]:
    """Turn one JobSpy row into the feed's job record (classified, not yet filtered)."""
    title = (row.get("title") or "").strip()
    company = (row.get("company") or "").strip()
    location = (row.get("location") or "").strip() or None
    description = row.get("description") or ""
    job_url = row.get("job_url") or ""
    firm = matcher.match(company)
    employer_type = classify.employer_type_for(company, firm)
    job_type = row.get("job_type")
    if isinstance(job_type, list):
        job_type = ",".join(str(j) for j in job_type)
    raw_id = row.get("id") or hashlib.sha1(job_url.encode()).hexdigest()[:16]
    # Same posting on several boards often spells the company differently ("Kimley-Horn" vs
    # "Kimley-Horn and Associates, Inc."), so use the canonical firm name when we know it.
    company_key = normalize_company(firm.name if firm else company)
    company_key = re.sub(r"\s+and associates$|\s+associates$", "", company_key)
    dedupe_key = hashlib.sha1(f"{company_key}|{_norm_title(title)}|{_city(location)}".encode()).hexdigest()[:16]
    desc_clean = re.sub(r"\s+", " ", re.sub(r"[#*_`>\[\]]", " ", description)).strip()
    return {
        "id": str(raw_id),
        "dedupe_key": dedupe_key,
        "title": title,
        "company": company,
        "location": location,
        "is_remote": bool(row.get("is_remote")) if row.get("is_remote") is not None else False,
        "job_type": job_type,
        "level": classify.level_for(title, description, job_type),
        "disciplines": classify.disciplines_for(title, description),
        "season": classify.season_for(title, description),
        "employer_type": employer_type,
        "target_firm": firm.name if firm else None,
        "firm_category": firm.category if firm else None,
        "relevance": classify.relevance(title, description, firm, employer_type),
        "salary": _salary(row),
        "date_posted": row.get("date_posted"),
        "first_seen": now_iso,
        "last_seen": now_iso,
        "sources": [row.get("site")] if row.get("site") else [],
        "job_url": job_url,
        "apply_url": row.get("job_url_direct") or job_url,
        "company_url": row.get("company_url_direct") or row.get("company_url"),
        "found_by": [row.get("_search_term")] if row.get("_search_term") else [],
        "description_snippet": desc_clean[:description_chars] or None,
    }


def now_utc_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
