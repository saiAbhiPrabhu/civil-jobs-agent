"""`civiljobs` command line. Output is JSON when piped (what agents want) and a table in a terminal.

Examples
  civiljobs refresh --mode hourly                 # scrape + update ./feed
  civiljobs search --level intern --location MD   # query the feed
  civiljobs new --hours 24 --json
  civiljobs call search_jobs '{"levels":["entry"],"disciplines":["structural"]}'
  civiljobs tools-schema --format responses       # function-calling schemas for Grok/OpenAI
  civiljobs serve --port 8000                     # REST + MCP (/mcp) over HTTP
  civiljobs mcp                                   # MCP over stdio
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from typing import Any


def _emit(data: Any, as_json: bool | None) -> None:
    if as_json is None:
        as_json = not sys.stdout.isatty()
    if as_json:
        print(json.dumps(data, indent=1, ensure_ascii=False, default=str))
        return
    jobs = data.get("jobs") if isinstance(data, dict) else None
    if isinstance(jobs, list):
        total = data.get("total_matches", data.get("returned", len(jobs)))
        print(f"{len(jobs)} shown / {total} matches   (feed: {data.get('feed_generated_at') or 'live'})\n")
        for j in jobs:
            flag = "🎯" if j.get("target_firm") else ("🏛 " if j.get("employer_type") == "public_agency" else "  ")
            disc = ",".join(j.get("disciplines") or []) or "-"
            season = f" [{j['season']}]" if j.get("season") else ""
            print(f"{flag} {j.get('company', '')[:28]:28} {j.get('title', '')[:52]:52}{season}")
            print(f"   {j.get('location') or '-'} · {j.get('level')} · {disc} · id={j.get('id')}")
            print(f"   {j.get('apply_url')}\n")
        if data.get("next_offset") is not None:
            print(f"... more: --offset {data['next_offset']}")
        return
    print(json.dumps(data, indent=1, ensure_ascii=False, default=str))


def _add_output(p: argparse.ArgumentParser) -> None:
    g = p.add_mutually_exclusive_group()
    g.add_argument("--json", dest="as_json", action="store_true", default=None, help="force JSON output")
    g.add_argument("--table", dest="as_json", action="store_false", help="force human output")


def _add_filters(p: argparse.ArgumentParser) -> None:
    p.add_argument("--level", action="append", choices=["intern", "entry", "mid", "senior", "unspecified"])
    p.add_argument("--discipline", action="append")
    p.add_argument("--location")
    p.add_argument("--target-firms", action="store_true", help="only curated civil/AEC firms")
    p.add_argument("--limit", type=int, default=25)


def _set_feed(feed: str | None) -> None:
    if not feed:
        return
    key = "CIVILJOBS_FEED_URL" if feed.startswith(("http://", "https://")) else "CIVILJOBS_FEED_PATH"
    os.environ[key] = feed


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="civiljobs", description="Civil engineering job finder (JobSpy) for humans and agents.")
    ap.add_argument("--feed", help="feed location: path to jobs.json or a URL (default ./feed/jobs.json)")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("refresh", help="scrape job boards and update the feed")
    p.add_argument("--mode", default="hourly", help="hourly (fast) or deep (daily catch-up); see searches.yaml")
    p.add_argument("--feed-dir", default="feed")
    p.add_argument("--dry-run", action="store_true", help="scrape and report, but don't write files")
    p.add_argument("--quiet", action="store_true")

    p = sub.add_parser("search", help="search the feed")
    p.add_argument("query", nargs="?", help="keywords, e.g. 'bridge'")
    _add_filters(p)
    p.add_argument("--company")
    p.add_argument("--employer-type", action="append", choices=["consulting_firm", "contractor", "public_agency", "other"])
    p.add_argument("--remote", action="store_true")
    p.add_argument("--season", help="e.g. 'Summer 2027'")
    p.add_argument("--hours", type=float, help="only jobs first seen within N hours")
    p.add_argument("--offset", type=int, default=0)
    _add_output(p)

    p = sub.add_parser("new", help="jobs first seen in the last N hours")
    p.add_argument("--hours", type=float, default=1)
    _add_filters(p)
    _add_output(p)

    p = sub.add_parser("job", help="full record for one job id")
    p.add_argument("job_id")
    _add_output(p)

    p = sub.add_parser("firms", help="curated firm list with open-job counts")
    p.add_argument("--category", choices=["design", "structural", "geotech_env", "water", "contractor"])
    p.add_argument("--hiring", action="store_true", help="only firms with open jobs")
    _add_output(p)

    p = sub.add_parser("hiring", help="companies ranked by open civil roles")
    p.add_argument("--min-jobs", type=int, default=1)
    p.add_argument("--level", action="append", choices=["intern", "entry", "mid", "senior", "unspecified"])
    p.add_argument("--target-firms", action="store_true")
    p.add_argument("--limit", type=int, default=50)
    _add_output(p)

    p = sub.add_parser("status", help="feed freshness and counts")
    _add_output(p)

    p = sub.add_parser("live", help="scrape the boards right now (slow)")
    p.add_argument("search_term")
    p.add_argument("--location", default="United States")
    p.add_argument("--hours-old", type=int, default=72)
    p.add_argument("--site", action="append", choices=["indeed", "linkedin", "glassdoor", "zip_recruiter", "google"])
    p.add_argument("--results", type=int, default=20)
    p.add_argument("--internships", action="store_true")
    _add_output(p)

    p = sub.add_parser("call", help="call any tool by name with JSON args (generic agent entry point)")
    p.add_argument("tool")
    p.add_argument("args", nargs="?", default="{}")

    p = sub.add_parser("tools-schema", help="print function-calling schemas")
    p.add_argument("--format", default="responses", choices=["responses", "chat", "mcp"])

    sub.add_parser("mcp", help="run the MCP server over stdio")

    p = sub.add_parser("serve", help="run REST + MCP over HTTP")
    p.add_argument("--host", default=os.environ.get("HOST", "0.0.0.0"))
    p.add_argument("--port", type=int, default=int(os.environ.get("PORT", "8000")))

    a = ap.parse_args(argv)
    _set_feed(a.feed)

    if a.cmd == "refresh":
        from .refresh import refresh

        log = None if a.quiet else (lambda m: print(m, file=sys.stderr))
        summary = refresh(mode=a.mode, feed_dir=a.feed_dir, dry_run=a.dry_run, log=log)
        print(json.dumps(summary, indent=1))
        return 0
    if a.cmd == "mcp":
        from .mcp_server import run_stdio

        run_stdio()
        return 0
    if a.cmd == "serve":
        from .server import run

        run(host=a.host, port=a.port)
        return 0
    if a.cmd == "tools-schema":
        from .agent import tool_schemas

        print(json.dumps(tool_schemas(a.format), indent=1))
        return 0
    if a.cmd == "call":
        from .agent import call_tool

        res = call_tool(a.tool, a.args)
        print(json.dumps(res, indent=1, ensure_ascii=False, default=str))
        return 1 if "error" in res and len(res) == 1 else 0

    from . import tools

    if a.cmd == "search":
        res = tools.search_jobs(
            query=a.query, levels=a.level, disciplines=a.discipline, location=a.location, company=a.company,
            target_firms_only=a.target_firms, employer_types=a.employer_type, remote_only=a.remote, season=a.season,
            seen_within_hours=a.hours, limit=a.limit, offset=a.offset,
        )
    elif a.cmd == "new":
        res = tools.get_new_jobs(hours=a.hours, levels=a.level, disciplines=a.discipline, location=a.location,
                                 target_firms_only=a.target_firms, limit=a.limit)
    elif a.cmd == "job":
        res = tools.get_job(a.job_id)
    elif a.cmd == "firms":
        res = tools.list_target_firms(category=a.category, hiring_only=a.hiring)
    elif a.cmd == "hiring":
        res = tools.get_hiring_companies(min_jobs=a.min_jobs, target_firms_only=a.target_firms, levels=a.level, limit=a.limit)
    elif a.cmd == "status":
        res = tools.feed_status()
    elif a.cmd == "live":
        res = tools.live_search(search_term=a.search_term, location=a.location, hours_old=a.hours_old, sites=a.site,
                                results_wanted=a.results, internships_only=a.internships)
    else:  # pragma: no cover
        ap.error(f"unknown command {a.cmd}")
        return 2
    _emit(res, a.as_json)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
