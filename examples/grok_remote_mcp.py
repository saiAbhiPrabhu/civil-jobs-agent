"""Grok calling your HOSTED civil-jobs MCP server (xAI "Remote MCP Tools").

xAI's servers connect to your MCP endpoint directly, so it must be reachable from the internet
(Render/Railway/Fly deploy, or a Cloudflare tunnel while testing - see docs/DEPLOY.md).

    pip install xai-sdk
    export XAI_API_KEY=...
    export CIVILJOBS_MCP_URL=https://<your-host>/mcp
    export CIVILJOBS_API_TOKEN=...            # same token the server was started with
    python examples/grok_remote_mcp.py "Which civil firms are hiring the most interns right now?"
"""

from __future__ import annotations

import os
import sys

from xai_sdk import Client
from xai_sdk.chat import user
from xai_sdk.tools import mcp

MODEL = os.environ.get("XAI_MODEL", "grok-4.7")


def main() -> None:
    question = " ".join(sys.argv[1:]) or "List new civil engineering internships from the last 24 hours with apply links."
    client = Client(api_key=os.environ["XAI_API_KEY"])
    chat = client.chat.create(
        model=MODEL,
        tools=[
            mcp(
                server_url=os.environ["CIVILJOBS_MCP_URL"],
                server_label="civiljobs",
                server_description="Civil engineering job feed (hourly JobSpy scrape) with search/new/firms tools.",
                authorization=os.environ.get("CIVILJOBS_API_TOKEN"),
                # Keep the slow live scraper out of Grok's hands unless you want it:
                allowed_tool_names=["search_jobs", "get_new_jobs", "get_job", "list_target_firms",
                                    "get_hiring_companies", "feed_status"],
            )
        ],
    )
    chat.append(user(question))
    response = chat.sample()
    print(response.content)


if __name__ == "__main__":
    main()
