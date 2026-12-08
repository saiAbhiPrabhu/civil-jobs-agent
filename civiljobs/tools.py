"""The agent-facing tool functions.

These typed functions are the single source of truth: the MCP server registers them
as-is, the REST API calls them, and `civiljobs tools-schema` turns them into
OpenAI/xAI function-calling schemas. Docstrings become tool descriptions, so they
are written for an LLM reader.
"""

from __future__ import annotations

import os
from typing import Annotated, Any, Literal, Optional

from pydantic import Field

from .config import load_firms, load_settings
from .firms import FirmMatcher
from .scraper import SearchSpec, build_job, now_utc_iso, run_searches
from .service import compact, get_index

Level = Literal["intern", "entry", "mid", "senior", "unspecified"]
Discipline = Literal[
    "structural", "transportation", "water", "geotechnical", "environmental",
    "land_development", "construction", "surveying", "municipal", "general_civil",
]
EmployerType = Literal["consulting_firm", "contractor", "public_agency", "other"]
FirmCategory = Literal["design", "structural", "geotech_env", "water", "contractor"]
Site = Literal["indeed", "linkedin", "glassdoor", "zip_recruiter", "google"]


def search_jobs(
    query: Annotated[Optional[str], Field(description="Free-text keywords matched against title, company, location and description, e.g. 'bridge' or 'Civil 3D'. All words must match.")] = None,
    levels: Annotated[Optional[list[Level]], Field(description="Seniority filter. 'intern' includes co-ops; 'entry' includes EIT / Engineer I / new grad.")] = None,
    disciplines: Annotated[Optional[list[Discipline]], Field(description="Civil sub-discipline filter (any match).")] = None,
    location: Annotated[Optional[str], Field(description="City, state name or 2-letter state code, e.g. 'Baltimore', 'Maryland', 'TX'.")] = None,
    company: Annotated[Optional[str], Field(description="Company name contains, e.g. 'Kimley-Horn'.")] = None,
    target_firms_only: Annotated[bool, Field(description="Only jobs at firms on the curated civil/AEC firm list.")] = False,
    employer_types: Annotated[Optional[list[EmployerType]], Field(description="consulting_firm, contractor, public_agency or other.")] = None,
    remote_only: Annotated[bool, Field(description="Only remote-flagged jobs.")] = False,
    season: Annotated[Optional[str], Field(description="Internship season text, e.g. 'Summer 2027'.")] = None,
    seen_within_hours: Annotated[Optional[float], Field(description="Only jobs this tool first saw within the last N hours.", ge=0)] = None,
    limit: Annotated[int, Field(description="Max results (1-200).", ge=1, le=200)] = 25,
    offset: Annotated[int, Field(description="Pagination offset; use next_offset from the previous call.", ge=0)] = 0,
) -> dict[str, Any]:
    """Search the cached civil engineering job feed (refreshed hourly from Indeed/LinkedIn via JobSpy).

    Fast and cheap - prefer this over live_search. Results are newest-first and compact; call get_job for
    the description snippet. Every job has an apply_url to give the user."""
    return get_index().search(
        query=query, levels=levels, disciplines=disciplines, location=location, company=company,
        target_firms_only=target_firms_only, employer_types=employer_types, remote_only=remote_only,
        season=season, seen_within_hours=seen_within_hours, limit=limit, offset=offset,
    )


def get_new_jobs(
    hours: Annotated[float, Field(description="Look-back window in hours since the job was first seen. Use 1 for an hourly check, 24 for a daily digest.", gt=0, le=720)] = 1,
    levels: Annotated[Optional[list[Level]], Field(description="Optional seniority filter.")] = None,
    disciplines: Annotated[Optional[list[Discipline]], Field(description="Optional discipline filter.")] = None,
    location: Annotated[Optional[str], Field(description="Optional city/state filter.")] = None,
    target_firms_only: Annotated[bool, Field(description="Only curated civil/AEC firms.")] = False,
    limit: Annotated[int, Field(ge=1, le=200)] = 50,
) -> dict[str, Any]:
    """List civil engineering jobs that appeared in the feed within the last N hours.

    Use this for 'what's new?' questions and scheduled digests."""
    return get_index().new_jobs(
        hours=hours, levels=levels, disciplines=disciplines, location=location,
        target_firms_only=target_firms_only, limit=limit,
    )


def get_job(
    job_id: Annotated[str, Field(description="The `id` field from search_jobs / get_new_jobs results.")],
) -> dict[str, Any]:
    """Get every stored field for one job, including the description snippet, sources and salary."""
    return get_index().get_job(job_id)


def list_target_firms(
    category: Annotated[Optional[FirmCategory], Field(description="Optional category filter.")] = None,
    hiring_only: Annotated[bool, Field(description="Only firms with at least one open job in the feed.")] = False,
) -> dict[str, Any]:
    """List the curated civil engineering / AEC firms this tool watches, with open-job counts."""
    return get_index().list_target_firms(category=category, hiring_only=hiring_only)


def get_hiring_companies(
    min_jobs: Annotated[int, Field(description="Only companies with at least this many open jobs.", ge=1)] = 1,
    target_firms_only: Annotated[bool, Field(description="Only curated civil/AEC firms.")] = False,
    levels: Annotated[Optional[list[Level]], Field(description="Count only these levels, e.g. ['intern'].")] = None,
    employer_types: Annotated[Optional[list[EmployerType]], Field(description="Optional employer type filter.")] = None,
    limit: Annotated[int, Field(ge=1, le=500)] = 50,
) -> dict[str, Any]:
    """Rank companies (firms, contractors, agencies) by how many civil roles they currently have open.

    Good for discovering civil firms that are actively hiring, including ones not on the curated list."""
    return get_index().hiring_companies(
        min_jobs=min_jobs, target_firms_only=target_firms_only, levels=levels,
        employer_types=employer_types, limit=limit,
    )


def feed_status() -> dict[str, Any]:
    """When the feed was last refreshed, how many jobs it holds (by level/discipline/employer type) and any scrape errors."""
    return get_index().status()


def live_search(
    search_term: Annotated[str, Field(description="What to search, e.g. 'bridge engineer intern' or a firm name like 'HNTB'.")],
    location: Annotated[Optional[str], Field(description="e.g. 'Seattle, WA' or 'United States'.")] = "United States",
    hours_old: Annotated[Optional[int], Field(description="Only postings from the last N hours.", ge=1, le=720)] = 72,
    sites: Annotated[Optional[list[Site]], Field(description="Job boards to query. Default: indeed only (fastest).")] = None,
    results_wanted: Annotated[int, Field(description="Per site (1-50).", ge=1, le=50)] = 20,
    internships_only: Annotated[bool, Field(description="Ask the boards for internships only.")] = False,
    keep_irrelevant: Annotated[bool, Field(description="Return non-civil results too (normally filtered out).")] = False,
) -> dict[str, Any]:
    """Run a fresh JobSpy scrape right now (slow: 10-60s, may be rate-limited).

    Only use when search_jobs lacks what the user needs (a niche term, a specific firm or city).
    Results are classified like the feed but are NOT saved to it."""
    if os.environ.get("CIVILJOBS_ALLOW_LIVE", "1").lower() in ("0", "false", "no"):
        return {"error": "live_search is disabled on this server (CIVILJOBS_ALLOW_LIVE=0). Use search_jobs instead."}
    settings = load_settings()
    matcher = FirmMatcher(load_firms())
    spec = SearchSpec(
        term=search_term,
        location=location,
        sites=list(sites or ["indeed"]),
        hours_old=hours_old,
        results_wanted=results_wanted,
        country_indeed=settings.country_indeed,
        job_type="internship" if internships_only else None,
        origin="live",
    )
    res = run_searches([spec], pause_seconds=0)
    now = now_utc_iso()
    jobs = [build_job(r, matcher, now, settings.description_chars) for r in res.rows]
    if not keep_irrelevant:
        jobs = [j for j in jobs if j["relevance"] >= settings.min_relevance]
    jobs.sort(key=lambda j: (-(j["relevance"] or 0), j.get("date_posted") or ""))
    return {
        "returned": len(jobs),
        "scraped": len(res.rows),
        "errors": res.errors,
        "jobs": [compact(j) | {"relevance": j["relevance"]} for j in jobs],
    }


ALL_TOOLS = [search_jobs, get_new_jobs, get_job, list_target_firms, get_hiring_companies, feed_status, live_search]
READ_ONLY_TOOLS = ALL_TOOLS  # nothing here writes anything
