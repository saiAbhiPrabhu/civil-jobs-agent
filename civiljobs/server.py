"""One HTTP server for every agent:

  /mcp            MCP over streamable HTTP  (Muse custom connector, Grok remote MCP, Claude, Cursor...)
  /api/...        REST + OpenAPI            (anything that speaks HTTP/JSON; docs at /docs, spec at /openapi.json)
  /feed/jobs.json the raw feed
  /health         liveness, no auth

Auth: set CIVILJOBS_API_TOKEN and every route except /health and / requires either
`Authorization: Bearer <token>` (a bare `Authorization: <token>` also works) or `X-API-Key: <token>`.

Env:
  CIVILJOBS_API_TOKEN     shared secret (strongly recommended when the server is public)
  CIVILJOBS_FEED_URL      read the feed from a URL (e.g. your repo's raw jobs.json) instead of disk
  CIVILJOBS_FEED_PATH     read the feed from a file (default ./feed/jobs.json)
  CIVILJOBS_ALLOW_LIVE    "0" disables the live_search tool
  CIVILJOBS_ALLOWED_HOSTS extra Host headers to accept, comma-separated (wildcards ok) - only matters
                          when no token is set; e.g. "my-tunnel.example.com"
"""

from __future__ import annotations

import hmac
import json
import os
from typing import Any, Optional

from fastapi import Body, FastAPI, HTTPException, Query
from fastapi.responses import JSONResponse

from . import tools
from .mcp_server import mcp
from .service import get_index

PUBLIC_PATHS = {"/", "/health"}
DEFAULT_ALLOWED_HOSTS = [
    "*.trycloudflare.com", "*.ngrok-free.app", "*.ngrok.app", "*.onrender.com", "*.up.railway.app",
    "*.fly.dev", "*.herokuapp.com", "*.run.app", "*.azurewebsites.net",
]


class TokenAuthMiddleware:
    """Pure-ASGI bearer/API-key check so it covers both the REST routes and the mounted MCP app."""

    def __init__(self, app, token: str | None):
        self.app = app
        self.token = token

    def _ok(self, headers: dict[bytes, bytes]) -> bool:
        supplied = []
        auth = headers.get(b"authorization", b"").decode().strip()
        if auth:
            supplied.append(auth[7:].strip() if auth.lower().startswith("bearer ") else auth)
        key = headers.get(b"x-api-key", b"").decode().strip()
        if key:
            supplied.append(key)
        return any(hmac.compare_digest(s.encode(), self.token.encode()) for s in supplied)

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or not self.token or scope.get("path") in PUBLIC_PATHS:
            return await self.app(scope, receive, send)
        if scope.get("method") == "OPTIONS":
            return await self.app(scope, receive, send)
        headers = {k.lower(): v for k, v in scope.get("headers", [])}
        if self._ok(headers):
            return await self.app(scope, receive, send)
        resp = JSONResponse(
            {"error": "unauthorized", "hint": "Send 'Authorization: Bearer <CIVILJOBS_API_TOKEN>' or 'X-API-Key'."},
            status_code=401,
            headers={"WWW-Authenticate": 'Bearer realm="civil-jobs"'},
        )
        await resp(scope, receive, send)


def create_app() -> Any:
    token = os.environ.get("CIVILJOBS_API_TOKEN") or None
    extra_hosts = [h.strip() for h in os.environ.get("CIVILJOBS_ALLOWED_HOSTS", "").split(",") if h.strip()]
    # With a token, DNS-rebinding protection adds nothing (a browser can't forge the token), so let any
    # Host through - this keeps tunnels and custom domains working with zero config.
    mcp_app = mcp.http_app(
        path="/mcp",
        stateless_http=True,
        json_response=True,
        host_origin_protection=False if token else "auto",
        allowed_hosts=None if token else ["localhost", "127.0.0.1", *DEFAULT_ALLOWED_HOSTS, *extra_hosts],
    )

    app = FastAPI(
        title="Civil Jobs Agent API",
        version="0.1.0",
        description="Civil engineering job feed (JobSpy, refreshed hourly) for AI agents. MCP endpoint: /mcp",
        lifespan=mcp_app.lifespan,
    )

    @app.get("/", include_in_schema=False)
    def root() -> dict[str, Any]:
        return {
            "name": "civil-jobs",
            "mcp_endpoint": "/mcp",
            "openapi": "/openapi.json",
            "docs": "/docs",
            "auth": "bearer token required" if token else "open (set CIVILJOBS_API_TOKEN to lock down)",
        }

    @app.get("/health", include_in_schema=False)
    def health() -> dict[str, Any]:
        return {"ok": True, "jobs": len(get_index().jobs)}

    @app.get("/api/jobs", operation_id="search_jobs", summary="Search the cached civil job feed")
    def api_search(
        query: Optional[str] = None,
        levels: Optional[list[tools.Level]] = Query(None),
        disciplines: Optional[list[tools.Discipline]] = Query(None),
        location: Optional[str] = None,
        company: Optional[str] = None,
        target_firms_only: bool = False,
        employer_types: Optional[list[tools.EmployerType]] = Query(None),
        remote_only: bool = False,
        season: Optional[str] = None,
        seen_within_hours: Optional[float] = Query(None, ge=0),
        limit: int = Query(25, ge=1, le=200),
        offset: int = Query(0, ge=0),
    ) -> dict[str, Any]:
        return tools.search_jobs(
            query=query, levels=levels, disciplines=disciplines, location=location, company=company,
            target_firms_only=target_firms_only, employer_types=employer_types, remote_only=remote_only,
            season=season, seen_within_hours=seen_within_hours, limit=limit, offset=offset,
        )

    @app.get("/api/jobs/new", operation_id="get_new_jobs", summary="Jobs first seen in the last N hours")
    def api_new(
        hours: float = Query(1, gt=0, le=720),
        levels: Optional[list[tools.Level]] = Query(None),
        disciplines: Optional[list[tools.Discipline]] = Query(None),
        location: Optional[str] = None,
        target_firms_only: bool = False,
        limit: int = Query(50, ge=1, le=200),
    ) -> dict[str, Any]:
        return tools.get_new_jobs(hours=hours, levels=levels, disciplines=disciplines, location=location,
                                  target_firms_only=target_firms_only, limit=limit)

    @app.get("/api/jobs/{job_id}", operation_id="get_job", summary="Full record for one job")
    def api_job(job_id: str) -> dict[str, Any]:
        res = tools.get_job(job_id)
        if not res["found"]:
            raise HTTPException(404, detail=res)
        return res

    @app.get("/api/firms", operation_id="list_target_firms", summary="Curated civil/AEC firms with open-job counts")
    def api_firms(category: Optional[tools.FirmCategory] = None, hiring_only: bool = False) -> dict[str, Any]:
        return tools.list_target_firms(category=category, hiring_only=hiring_only)

    @app.get("/api/companies/hiring", operation_id="get_hiring_companies", summary="Companies ranked by open civil roles")
    def api_hiring(
        min_jobs: int = Query(1, ge=1),
        target_firms_only: bool = False,
        levels: Optional[list[tools.Level]] = Query(None),
        employer_types: Optional[list[tools.EmployerType]] = Query(None),
        limit: int = Query(50, ge=1, le=500),
    ) -> dict[str, Any]:
        return tools.get_hiring_companies(min_jobs=min_jobs, target_firms_only=target_firms_only, levels=levels,
                                          employer_types=employer_types, limit=limit)

    @app.get("/api/status", operation_id="feed_status", summary="Feed freshness, counts and scrape errors")
    def api_status() -> dict[str, Any]:
        return tools.feed_status()

    @app.post("/api/live-search", operation_id="live_search", summary="Scrape the job boards right now (slow)")
    def api_live(body: dict[str, Any] = Body(..., examples=[{"search_term": "bridge engineer intern", "location": "Texas"}])) -> dict[str, Any]:
        if "search_term" not in body:
            raise HTTPException(422, detail="search_term is required")
        allowed = {"search_term", "location", "hours_old", "sites", "results_wanted", "internships_only", "keep_irrelevant"}
        return tools.live_search(**{k: v for k, v in body.items() if k in allowed})

    @app.get("/feed/jobs.json", include_in_schema=False)
    def raw_feed() -> JSONResponse:
        idx = get_index()
        return JSONResponse({"generated_at": idx._data.get("generated_at"), "count": len(idx.jobs), "jobs": idx.jobs})

    # MCP last so the explicit routes above win.
    app.mount("/", mcp_app)
    return TokenAuthMiddleware(app, token)


def run(host: str = "0.0.0.0", port: int = 8000) -> None:
    import uvicorn

    uvicorn.run(create_app(), host=host, port=port, proxy_headers=True, forwarded_allow_ips="*")
