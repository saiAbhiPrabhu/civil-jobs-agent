"""MCP server exposing the civil job tools.

Transports:
  * stdio             -> `civiljobs mcp`            (Claude Desktop, Cursor, an agent VM that can pip install)
  * streamable HTTP   -> `civiljobs serve`          (Muse custom connector, Grok remote MCP; mounted at /mcp)
"""

from __future__ import annotations

import json

from fastmcp import FastMCP

from . import tools
from .service import get_index

INSTRUCTIONS = """\
Civil engineering job finder (data scraped hourly from Indeed/LinkedIn with JobSpy, then filtered to civil,
structural, transportation, water, geotechnical, land-development and construction-engineering roles).

How to use:
- Start with search_jobs (cached, fast). Filter with levels=['intern'] or ['entry'] for students/new grads,
  disciplines=[...], location='Maryland' or 'TX', target_firms_only=true for the curated firm list.
- 'What's new?' -> get_new_jobs(hours=1) for hourly checks or hours=24 for a daily digest.
- 'Who is hiring?' -> get_hiring_companies; 'which firms do you track?' -> list_target_firms.
- get_job(id) returns the description snippet. Always give the user the apply_url.
- live_search scrapes the job boards on demand and is slow; use it only when the feed has nothing relevant.
- first_seen is when this tool first saw the posting (UTC); date_posted is the board's date (may be null).
"""

mcp = FastMCP(name="civil-jobs", instructions=INSTRUCTIONS, version="0.1.0")

for _fn in tools.ALL_TOOLS:
    mcp.tool(
        _fn,
        annotations={
            "readOnlyHint": True,
            "openWorldHint": _fn is tools.live_search,
            "idempotentHint": _fn is not tools.live_search,
        },
        timeout=120 if _fn is tools.live_search else 30,
    )


@mcp.resource("civiljobs://status", mime_type="application/json", description="Feed freshness and counts.")
def status_resource() -> str:
    return json.dumps(get_index().status(), indent=1)


@mcp.resource("civiljobs://firms", mime_type="application/json", description="Curated civil/AEC firm list with open-job counts.")
def firms_resource() -> str:
    return json.dumps(get_index().list_target_firms(), indent=1)


@mcp.resource("civiljobs://new/24h", mime_type="application/json", description="Jobs first seen in the last 24 hours.")
def new_24h_resource() -> str:
    return json.dumps(get_index().new_jobs(hours=24, limit=200), indent=1)


@mcp.prompt(description="Write a short digest of new civil engineering openings for a job seeker.")
def job_digest(hours: int = 24, level: str = "intern", location: str = "") -> str:
    where = f" in or near {location}" if location else ""
    return (
        f"Call get_new_jobs(hours={hours}, levels=['{level}']{', location=' + repr(location) if location else ''}). "
        f"Summarise the best civil engineering {level} openings{where}: group by company, flag curated target firms, "
        "include season (e.g. Summer 2027) when known, and end each line with the apply_url. "
        "If nothing is new, call search_jobs with the same filters and mention the most recent ones instead."
    )


def run_stdio() -> None:
    mcp.run(transport="stdio", show_banner=False)
