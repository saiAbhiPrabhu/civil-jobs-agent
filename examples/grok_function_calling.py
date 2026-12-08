"""Grok bot that uses the civil-jobs tools via FUNCTION CALLING (no server to host).

The tools run inside this script and read the hourly feed from GitHub, so all you need is
an xAI API key and the raw URL of your repo's feed/jobs.json.

    pip install -e ".[grok]"
    export XAI_API_KEY=...
    export CIVILJOBS_FEED_URL=https://raw.githubusercontent.com/<you>/<repo>/main/feed/jobs.json

    python examples/grok_function_calling.py "Any new structural internships in Texas?"
    python examples/grok_function_calling.py --digest 24            # daily digest
    WEBHOOK_URL=https://discord.com/api/webhooks/... python examples/grok_function_calling.py --digest 1

Pair `--digest 1` with cron / Task Scheduler / a GitHub Action to get an hourly Grok-written summary.
"""

from __future__ import annotations

import argparse
import json
import os
import sys

from xai_sdk import Client
from xai_sdk.chat import system, tool, tool_result, user

from civiljobs.agent import call_tool, tool_schemas

MODEL = os.environ.get("XAI_MODEL", "grok-4.7")
SYSTEM = (
    "You help a civil engineering student/new grad find jobs. Use the civil-jobs tools; prefer search_jobs and "
    "get_new_jobs over live_search. Always include the apply_url for every job you mention. Be concise."
)


def build_tools():
    return [tool(name=t["name"], description=t["description"], parameters=t["parameters"]) for t in tool_schemas("responses")]


def ask(question: str, max_rounds: int = 6) -> str:
    client = Client(api_key=os.environ["XAI_API_KEY"])
    chat = client.chat.create(model=MODEL, tools=build_tools())
    chat.append(system(SYSTEM))
    chat.append(user(question))
    for _ in range(max_rounds):
        response = chat.sample()
        chat.append(response)
        if not response.tool_calls:
            return response.content
        for tc in response.tool_calls:
            result = call_tool(tc.function.name, tc.function.arguments)
            print(f"  [tool] {tc.function.name}({tc.function.arguments}) -> {len(json.dumps(result))} bytes", file=sys.stderr)
            chat.append(tool_result(json.dumps(result, default=str), tool_call_id=tc.id))
    return "Stopped after too many tool rounds."


def post_webhook(text: str) -> None:
    url = os.environ.get("WEBHOOK_URL")
    if not url:
        return
    import httpx

    # Discord uses "content", Slack uses "text" - send both, each ignores the other.
    httpx.post(url, json={"content": text[:1900], "text": text}, timeout=20).raise_for_status()


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("question", nargs="?")
    ap.add_argument("--digest", type=float, help="summarise jobs first seen in the last N hours")
    ap.add_argument("--level", default="intern", help="for --digest: intern | entry | ...")
    a = ap.parse_args()
    if a.digest:
        q = (f"Call get_new_jobs(hours={a.digest}, levels=['{a.level}']). Write a short digest grouped by company "
             "with apply links. If there is nothing new, say so in one line.")
    elif a.question:
        q = a.question
    else:
        ap.error("give a question or --digest N")
    answer = ask(q)
    print(answer)
    if a.digest:
        post_webhook(answer)


if __name__ == "__main__":
    main()
