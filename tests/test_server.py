"""HTTP server: REST with auth, MCP over real streamable HTTP, host checks."""

import asyncio
import socket
import threading
import time

import pytest
from fastapi.testclient import TestClient
from fastmcp import Client

from tests.test_mcp_and_agent import EXPECTED_TOOLS


def test_rest_api_with_auth(feed, monkeypatch):
    monkeypatch.setenv("CIVILJOBS_API_TOKEN", "s3cret")
    from civiljobs.server import create_app

    with TestClient(create_app()) as client:
        assert client.get("/health").status_code == 200
        assert client.get("/api/jobs").status_code == 401
        h = {"Authorization": "Bearer s3cret"}
        r = client.get("/api/jobs", params={"levels": ["entry"], "location": "VA"}, headers=h)
        assert r.status_code == 200 and r.json()["jobs"][0]["company"] == "Small Local Engineering LLC"
        assert client.get("/api/jobs", headers={"X-API-Key": "s3cret"}).status_code == 200
        assert client.get("/api/jobs", headers={"Authorization": "s3cret"}).status_code == 200  # bare token
        jid = r.json()["jobs"][0]["id"]
        assert client.get(f"/api/jobs/{jid}", headers=h).json()["found"] is True
        assert client.get("/api/jobs/nope", headers=h).status_code == 404
        assert client.get("/api/firms", params={"hiring_only": True}, headers=h).json()["count"] == 4
        assert client.get("/api/companies/hiring", headers=h).json()["count"] == 6
        assert client.get("/api/status", headers=h).json()["total_jobs"] == 6
        spec = client.get("/openapi.json", headers=h).json()
        ops = {op["operationId"] for p in spec["paths"].values() for op in p.values()}
        assert {"search_jobs", "get_new_jobs", "get_job", "live_search"} <= ops


def _free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def test_mcp_over_real_http_with_token(feed, monkeypatch):
    """What Muse / Grok actually do: streamable HTTP to /mcp with a bearer token."""
    import uvicorn

    monkeypatch.setenv("CIVILJOBS_API_TOKEN", "tok-123")
    from civiljobs.server import create_app

    port = _free_port()
    server = uvicorn.Server(uvicorn.Config(create_app(), host="127.0.0.1", port=port, log_level="warning"))
    t = threading.Thread(target=server.run, daemon=True)
    t.start()
    for _ in range(100):
        if server.started:
            break
        time.sleep(0.05)

    async def go():
        async with Client(f"http://127.0.0.1:{port}/mcp", auth="tok-123") as c:
            names = {t.name for t in await c.list_tools()}
            assert names == EXPECTED_TOOLS
            r = await c.call_tool("search_jobs", {"disciplines": ["transportation"]})
            assert r.structured_content["jobs"][0]["company"] == "HNTB Corporation"
        with pytest.raises(Exception):
            async with Client(f"http://127.0.0.1:{port}/mcp", auth="wrong") as c:
                await c.list_tools()

    try:
        asyncio.run(go())
        # A tunnel/custom domain Host header must still work when a token is set.
        import httpx

        r = httpx.post(
            f"http://127.0.0.1:{port}/mcp",
            headers={"Host": "my-tunnel.trycloudflare.com", "Authorization": "Bearer tok-123",
                     "Accept": "application/json, text/event-stream", "Content-Type": "application/json"},
            json={"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}},
        )
        assert r.status_code == 200, r.text
        assert "search_jobs" in r.text
    finally:
        server.should_exit = True
        t.join(timeout=5)


def test_no_token_host_protection(feed, monkeypatch):
    monkeypatch.delenv("CIVILJOBS_API_TOKEN", raising=False)
    monkeypatch.setenv("CIVILJOBS_ALLOWED_HOSTS", "jobs.example.org")
    import uvicorn
    from civiljobs.server import create_app
    import httpx

    port = _free_port()
    server = uvicorn.Server(uvicorn.Config(create_app(), host="127.0.0.1", port=port, log_level="warning"))
    t = threading.Thread(target=server.run, daemon=True)
    t.start()
    for _ in range(100):
        if server.started:
            break
        time.sleep(0.05)
    body = {"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}}
    hdr = {"Accept": "application/json, text/event-stream", "Content-Type": "application/json"}
    try:
        ok = httpx.post(f"http://127.0.0.1:{port}/mcp", headers={**hdr, "Host": "abc.trycloudflare.com"}, json=body)
        custom = httpx.post(f"http://127.0.0.1:{port}/mcp", headers={**hdr, "Host": "jobs.example.org"}, json=body)
        evil = httpx.post(f"http://127.0.0.1:{port}/mcp", headers={**hdr, "Host": "evil.com"}, json=body)
        assert ok.status_code == 200 and custom.status_code == 200
        assert evil.status_code == 421
        assert httpx.get(f"http://127.0.0.1:{port}/api/status").status_code == 200  # open without token
    finally:
        server.should_exit = True
        t.join(timeout=5)
