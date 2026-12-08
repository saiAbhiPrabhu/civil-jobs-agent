"""Read side: loads the feed (local file or URL) and answers queries.

Every agent interface (MCP, REST, CLI, function calling) goes through `JobIndex`,
so they all return identical data.

Where the feed comes from (first that is set wins):
  CIVILJOBS_FEED_URL   e.g. https://raw.githubusercontent.com/<you>/<repo>/main/feed/jobs.json
  CIVILJOBS_FEED_PATH  e.g. /data/feed/jobs.json
  ./feed/jobs.json     default
"""

from __future__ import annotations

import json
import os
import threading
import time
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Iterable

from .config import load_firms
from .firms import normalize_company

US_STATES = {
    "AL": "Alabama", "AK": "Alaska", "AZ": "Arizona", "AR": "Arkansas", "CA": "California", "CO": "Colorado",
    "CT": "Connecticut", "DE": "Delaware", "DC": "District of Columbia", "FL": "Florida", "GA": "Georgia",
    "HI": "Hawaii", "ID": "Idaho", "IL": "Illinois", "IN": "Indiana", "IA": "Iowa", "KS": "Kansas",
    "KY": "Kentucky", "LA": "Louisiana", "ME": "Maine", "MD": "Maryland", "MA": "Massachusetts", "MI": "Michigan",
    "MN": "Minnesota", "MS": "Mississippi", "MO": "Missouri", "MT": "Montana", "NE": "Nebraska", "NV": "Nevada",
    "NH": "New Hampshire", "NJ": "New Jersey", "NM": "New Mexico", "NY": "New York", "NC": "North Carolina",
    "ND": "North Dakota", "OH": "Ohio", "OK": "Oklahoma", "OR": "Oregon", "PA": "Pennsylvania",
    "RI": "Rhode Island", "SC": "South Carolina", "SD": "South Dakota", "TN": "Tennessee", "TX": "Texas",
    "UT": "Utah", "VT": "Vermont", "VA": "Virginia", "WA": "Washington", "WV": "West Virginia",
    "WI": "Wisconsin", "WY": "Wyoming",
}
_NAME_TO_ABBR = {v.lower(): k for k, v in US_STATES.items()}

COMPACT_FIELDS = (
    "id", "title", "company", "location", "level", "disciplines", "season", "employer_type", "target_firm",
    "salary", "is_remote", "date_posted", "first_seen", "apply_url",
)


def _parse_iso(s: str | None) -> datetime | None:
    if not s:
        return None
    try:
        dt = datetime.fromisoformat(str(s).replace("Z", "+00:00"))
    except ValueError:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def _location_needles(location: str) -> list[str]:
    """'Maryland' -> ['maryland', ', md'] ; 'MD' -> ['md', 'maryland'] ; 'Baltimore, MD' -> ['baltimore, md']."""
    q = location.strip().lower()
    needles = [q]
    if len(q) == 2 and q.upper() in US_STATES:
        needles = [f", {q}", US_STATES[q.upper()].lower()]
        if q.upper() == "DC":
            needles.append("washington, dc")
    elif q in _NAME_TO_ABBR:
        needles.append(f", {_NAME_TO_ABBR[q].lower()}")
    return needles


def compact(job: dict) -> dict:
    return {k: job.get(k) for k in COMPACT_FIELDS}


class JobIndex:
    def __init__(self, feed_url: str | None = None, feed_path: str | Path | None = None, ttl_seconds: int = 600):
        self.feed_url = feed_url
        self.feed_path = Path(feed_path) if feed_path else None
        self.ttl = ttl_seconds
        self._lock = threading.Lock()
        self._data: dict[str, Any] = {"jobs": []}
        self._loaded_at = 0.0
        self._mtime = None
        self._firms = None

    @classmethod
    def from_env(cls) -> "JobIndex":
        url = os.environ.get("CIVILJOBS_FEED_URL")
        path = os.environ.get("CIVILJOBS_FEED_PATH") or (None if url else "feed/jobs.json")
        return cls(feed_url=url, feed_path=path, ttl_seconds=int(os.environ.get("CIVILJOBS_FEED_TTL", "600")))

    @classmethod
    def from_jobs(cls, jobs: list[dict], generated_at: str | None = None, last_run: dict | None = None) -> "JobIndex":
        idx = cls()
        idx._data = {"jobs": jobs, "generated_at": generated_at, "last_run": last_run or {}}
        idx._loaded_at = float("inf")
        return idx

    # ---- loading -------------------------------------------------------------------------
    def _load(self) -> None:
        if self.feed_url:
            import httpx

            r = httpx.get(self.feed_url, timeout=30, follow_redirects=True)
            r.raise_for_status()
            self._data = r.json()
        elif self.feed_path and self.feed_path.is_file():
            self._data = json.loads(self.feed_path.read_text())
            self._mtime = self.feed_path.stat().st_mtime
        else:
            self._data = {"jobs": [], "generated_at": None, "last_run": {"note": "feed not found; run `civiljobs refresh`"}}
        self._loaded_at = time.time()

    def _ensure_fresh(self) -> None:
        with self._lock:
            stale = time.time() - self._loaded_at > self.ttl
            changed = (
                self.feed_path is not None
                and self.feed_path.is_file()
                and self.feed_path.stat().st_mtime != self._mtime
                and not self.feed_url
            )
            if self._loaded_at != float("inf") and (stale or changed or self._loaded_at == 0):
                try:
                    self._load()
                except Exception as exc:  # keep serving the last good copy
                    self._data.setdefault("last_run", {})["load_error"] = str(exc)[:300]
                    self._loaded_at = time.time()

    @property
    def jobs(self) -> list[dict]:
        self._ensure_fresh()
        return self._data.get("jobs", [])

    @property
    def firms(self):
        if self._firms is None:
            self._firms = load_firms()
        return self._firms

    # ---- queries -------------------------------------------------------------------------
    def search(
        self,
        query: str | None = None,
        levels: Iterable[str] | None = None,
        disciplines: Iterable[str] | None = None,
        location: str | None = None,
        company: str | None = None,
        target_firms_only: bool = False,
        employer_types: Iterable[str] | None = None,
        remote_only: bool = False,
        season: str | None = None,
        seen_within_hours: float | None = None,
        limit: int = 25,
        offset: int = 0,
        full: bool = False,
    ) -> dict[str, Any]:
        jobs = self.jobs
        levels = set(levels or [])
        disciplines = set(disciplines or [])
        employer_types = set(employer_types or [])
        tokens = [t for t in (query or "").lower().split() if t]
        loc_needles = _location_needles(location) if location else []
        company_norm = normalize_company(company) if company else ""
        cutoff = datetime.now(timezone.utc) - timedelta(hours=seen_within_hours) if seen_within_hours else None
        season_q = (season or "").lower().strip()

        out = []
        for j in jobs:
            if levels and j.get("level") not in levels:
                continue
            if disciplines and not disciplines.intersection(j.get("disciplines") or []):
                continue
            if employer_types and j.get("employer_type") not in employer_types:
                continue
            if target_firms_only and not j.get("target_firm"):
                continue
            if remote_only and not j.get("is_remote"):
                continue
            if season_q and season_q not in (j.get("season") or "").lower():
                continue
            if loc_needles:
                loc = (j.get("location") or "").lower()
                if not any(n in loc for n in loc_needles):
                    continue
            if company_norm:
                hay = f"{normalize_company(j.get('company'))} {normalize_company(j.get('target_firm'))}"
                if company_norm not in hay:
                    continue
            if tokens:
                hay = " ".join(
                    str(x) for x in (j.get("title"), j.get("company"), j.get("location"), " ".join(j.get("disciplines") or []), j.get("description_snippet"))
                ).lower()
                if not all(t in hay for t in tokens):
                    continue
            if cutoff:
                seen = _parse_iso(j.get("first_seen"))
                if not seen or seen < cutoff:
                    continue
            out.append(j)

        limit = max(1, min(int(limit or 25), 200))
        offset = max(0, int(offset or 0))
        page = out[offset : offset + limit]
        return {
            "total_matches": len(out),
            "returned": len(page),
            "offset": offset,
            "next_offset": offset + len(page) if offset + len(page) < len(out) else None,
            "feed_generated_at": self._data.get("generated_at"),
            "jobs": page if full else [compact(j) for j in page],
        }

    def new_jobs(self, hours: float = 1.0, **filters: Any) -> dict[str, Any]:
        return self.search(seen_within_hours=hours, **filters)

    def get_job(self, job_id: str) -> dict[str, Any]:
        for j in self.jobs:
            if j.get("id") == job_id:
                return {"found": True, "job": j}
        return {"found": False, "job": None, "hint": "IDs come from search_jobs / get_new_jobs results."}

    def list_target_firms(self, category: str | None = None, hiring_only: bool = False) -> dict[str, Any]:
        counts = Counter(j.get("target_firm") for j in self.jobs if j.get("target_firm"))
        firms = []
        for f in self.firms:
            if category and f.category != category:
                continue
            n = counts.get(f.name, 0)
            if hiring_only and n == 0:
                continue
            firms.append({"name": f.name, "category": f.category, "open_jobs": n})
        firms.sort(key=lambda x: (-x["open_jobs"], x["name"]))
        return {"count": len(firms), "firms": firms}

    def hiring_companies(
        self,
        min_jobs: int = 1,
        target_firms_only: bool = False,
        levels: Iterable[str] | None = None,
        employer_types: Iterable[str] | None = None,
        limit: int = 50,
    ) -> dict[str, Any]:
        levels = set(levels or [])
        employer_types = set(employer_types or [])
        groups: dict[str, dict[str, Any]] = {}
        level_counts: dict[str, Counter] = defaultdict(Counter)
        for j in self.jobs:
            if levels and j.get("level") not in levels:
                continue
            if employer_types and j.get("employer_type") not in employer_types:
                continue
            if target_firms_only and not j.get("target_firm"):
                continue
            name = j.get("target_firm") or j.get("company") or "Unknown"
            g = groups.setdefault(
                name,
                {"company": name, "is_target_firm": bool(j.get("target_firm")), "employer_type": j.get("employer_type"),
                 "open_jobs": 0, "locations": set(), "newest_first_seen": None},
            )
            g["open_jobs"] += 1
            if j.get("location"):
                g["locations"].add(j["location"])
            if not g["newest_first_seen"] or (j.get("first_seen") or "") > g["newest_first_seen"]:
                g["newest_first_seen"] = j.get("first_seen")
            level_counts[name][j.get("level") or "unspecified"] += 1
        rows = []
        for name, g in groups.items():
            if g["open_jobs"] < min_jobs:
                continue
            g["locations"] = sorted(g["locations"])[:8]
            g["by_level"] = dict(level_counts[name])
            rows.append(g)
        rows.sort(key=lambda g: (-g["open_jobs"], g["company"]))
        limit = max(1, min(int(limit or 50), 500))
        return {"count": len(rows), "companies": rows[:limit]}

    def status(self) -> dict[str, Any]:
        jobs = self.jobs
        return {
            "feed_generated_at": self._data.get("generated_at"),
            "source": self.feed_url or (str(self.feed_path) if self.feed_path else "in-memory"),
            "total_jobs": len(jobs),
            "by_level": dict(Counter(j.get("level") for j in jobs)),
            "by_discipline": dict(Counter(d for j in jobs for d in (j.get("disciplines") or []))),
            "by_employer_type": dict(Counter(j.get("employer_type") for j in jobs)),
            "target_firm_jobs": sum(1 for j in jobs if j.get("target_firm")),
            "last_run": self._data.get("last_run"),
        }


_INDEX: JobIndex | None = None


def get_index() -> JobIndex:
    global _INDEX
    if _INDEX is None:
        _INDEX = JobIndex.from_env()
    return _INDEX


def set_index(index: JobIndex | None) -> None:
    global _INDEX
    _INDEX = index
