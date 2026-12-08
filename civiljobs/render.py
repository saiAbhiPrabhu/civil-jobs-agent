"""Human-readable outputs: the feed README (Simplify-style tables) and a CSV."""

from __future__ import annotations

import csv
from pathlib import Path
from typing import Any

CSV_FIELDS = [
    "id", "first_seen", "date_posted", "company", "title", "location", "level", "disciplines", "season",
    "employer_type", "target_firm", "salary", "is_remote", "apply_url", "job_url", "sources",
]

_SECTIONS = [
    ("🎓 Internships & co-ops", {"intern"}),
    ("🌱 Entry-level / EIT", {"entry"}),
    ("🧱 Other levels", {"mid", "senior", "unspecified"}),
]


def _cell(s: Any) -> str:
    return str(s or "").replace("|", "/").replace("\n", " ").strip()


def _age(job: dict) -> str:
    return (job.get("first_seen") or "")[:16].replace("T", " ")


def readme(jobs: list[dict], summary: dict, rows_per_section: int = 150) -> str:
    lines = [
        "# Civil Engineering Jobs Feed",
        "",
        f"Updated **{summary.get('ran_at', '')} UTC** · {len(jobs)} open roles tracked · "
        f"{summary.get('new_jobs', 0)} new in the last run.",
        "",
        "Legend: 🎯 target firm · 🏗️ contractor · 🏛️ public agency. Machine-readable: "
        "[`jobs.json`](jobs.json) · [`new.json`](new.json) · [`jobs.csv`](jobs.csv).",
        "",
    ]
    for title, levels in _SECTIONS:
        section = [j for j in jobs if j.get("level") in levels][:rows_per_section]
        lines += [f"## {title} ({sum(1 for j in jobs if j.get('level') in levels)})", ""]
        if not section:
            lines += ["_None right now._", ""]
            continue
        lines += ["| Company | Role | Location | Discipline | First seen (UTC) | Apply |", "|---|---|---|---|---|---|"]
        for j in section:
            badge = ""
            if j.get("employer_type") == "contractor":
                badge = "🏗️ "
            elif j.get("target_firm"):
                badge = "🎯 "
            elif j.get("employer_type") == "public_agency":
                badge = "🏛️ "
            role = _cell(j.get("title"))
            if j.get("season"):
                role += f" ({j['season']})"
            disc = ", ".join(d.replace("_", " ") for d in j.get("disciplines") or []) or "—"
            link = j.get("apply_url") or j.get("job_url")
            lines.append(
                f"| {badge}{_cell(j.get('company'))} | {role} | {_cell(j.get('location'))} | {disc} | {_age(j)} | "
                f"[Apply]({link}) |"
            )
        lines.append("")
    errs = summary.get("errors_by_site") or {}
    if errs:
        lines += ["<details><summary>Scrape warnings from the last run</summary>", ""]
        lines += [f"- {site}: {n} failed searches" for site, n in errs.items()]
        lines += ["", "</details>", ""]
    return "\n".join(lines)


def write_csv(jobs: list[dict], path: Path) -> None:
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=CSV_FIELDS, extrasaction="ignore")
        w.writeheader()
        for j in jobs:
            row = dict(j)
            row["disciplines"] = ";".join(j.get("disciplines") or [])
            row["sources"] = ";".join(j.get("sources") or [])
            w.writerow(row)
