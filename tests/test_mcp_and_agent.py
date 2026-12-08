"""MCP (in-memory), function-calling helpers and live search."""

import asyncio
import json

from fastmcp import Client

EXPECTED_TOOLS = {"search_jobs", "get_new_jobs", "get_job", "list_target_firms", "get_hiring_companies", "feed_status", "live_search"}


def test_mcp_in_memory(feed):
    from civiljobs.mcp_server import mcp

    async def go():
        async with Client(mcp) as c:
            tools = await c.list_tools()
            assert {t.name for t in tools} == EXPECTED_TOOLS
            assert all(t.annotations.read_only_hint for t in tools)
            r = await c.call_tool("search_jobs", {"levels": ["intern"]})
            assert r.structured_content["total_matches"] == 1
            r = await c.call_tool("get_new_jobs", {"hours": 2, "target_firms_only": True})
            assert r.structured_content["total_matches"] == 4
            res = await c.read_resource("civiljobs://status")
            assert json.loads(res[0].text)["total_jobs"] == 6
            prompts = await c.list_prompts()
            assert prompts[0].name == "job_digest"

    asyncio.run(go())


def test_function_calling_helpers(feed):
    from civiljobs.agent import call_tool, tool_schemas

    resp = tool_schemas("responses")
    assert {t["name"] for t in resp} == EXPECTED_TOOLS
    s = next(t for t in resp if t["name"] == "search_jobs")
    assert s["type"] == "function"
    levels = s["parameters"]["properties"]["levels"]
    assert levels["type"] == "array" and "intern" in levels["items"]["enum"]  # anyOf/null collapsed
    chat = tool_schemas("chat")
    assert chat[0]["function"]["name"] in EXPECTED_TOOLS

    out = call_tool("search_jobs", '{"location": "TX"}')
    assert out["jobs"][0]["company"] == "Walter P Moore"
    bad = call_tool("search_jobs", {"levels": ["wizard"]})
    assert "error" in bad


def test_live_search_uses_jobspy(feed, monkeypatch):
    from tests.conftest import FakeScraper
    import civiljobs.scraper as scraper
    from civiljobs import tools

    fake = FakeScraper()
    monkeypatch.setattr(scraper, "_default_scrape_fn", lambda: fake)
    out = tools.live_search("civil engineer", location="Maryland", hours_old=24, sites=["indeed", "linkedin"])
    assert fake.calls[0]["search_term"] == "civil engineer" and fake.calls[0]["site_name"] == ["indeed", "linkedin"]
    assert out["scraped"] == 11 and out["returned"] == 7  # both KH copies kept (live results are not deduped)
    assert all(j["relevance"] >= 5 for j in out["jobs"])
    monkeypatch.setenv("CIVILJOBS_ALLOW_LIVE", "0")
    assert "error" in tools.live_search("x")
