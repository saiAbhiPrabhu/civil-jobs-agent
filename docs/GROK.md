# Connecting Grok (xAI API)

Two ways, depending on whether you host the server.

## 1. Function calling — no hosting (simplest for a bot)

Your bot process runs the tools itself and reads the hourly feed straight from GitHub.

```bash
pip install -e ".[grok]"
export XAI_API_KEY=...
export CIVILJOBS_FEED_URL=https://raw.githubusercontent.com/YOU/REPO/main/feed/jobs.json
python examples/grok_function_calling.py "Which firms posted bridge internships this week?"
python examples/grok_function_calling.py --digest 1            # what appeared in the last hour
WEBHOOK_URL=https://discord.com/api/webhooks/... python examples/grok_function_calling.py --digest 1
```

In your own bot code:

```python
from civiljobs.agent import tool_schemas, call_tool   # or acall_tool inside async code
tools = tool_schemas("responses")   # xAI Responses API / xai_sdk tool() shape
tools = tool_schemas("chat")        # legacy Chat Completions shape
result = call_tool(name, arguments_json_string)   # returns a dict; errors come back as {"error": ...}
```

Or from any language: `civiljobs tools-schema --format responses > tools.json` and
`civiljobs call <tool> '<json args>'`.

## 2. Remote MCP — Grok calls your hosted server

xAI's servers connect to your MCP endpoint (streamable HTTP), so it must be publicly reachable — see
[DEPLOY.md](DEPLOY.md).

Python (`xai_sdk`) — see `examples/grok_remote_mcp.py`:

```python
from xai_sdk.tools import mcp
mcp(server_url="https://YOUR-HOST/mcp", server_label="civiljobs",
    authorization=os.environ["CIVILJOBS_API_TOKEN"],
    allowed_tool_names=["search_jobs", "get_new_jobs", "get_job", "list_target_firms",
                        "get_hiring_companies", "feed_status"])
```

OpenAI-compatible Responses API (`https://api.x.ai/v1`):

```bash
curl https://api.x.ai/v1/responses \
  -H "Authorization: Bearer $XAI_API_KEY" -H "Content-Type: application/json" \
  -d '{
    "model": "grok-4.7",
    "input": [{"role": "user", "content": "New civil engineering internships in the last 24 hours?"}],
    "tools": [{"type": "mcp", "server_url": "https://YOUR-HOST/mcp", "server_label": "civiljobs",
               "authorization": "'"$CIVILJOBS_API_TOKEN"'"}]
  }'
```

Notes
- `server_label` prefixes the tool names Grok sees.
- The server accepts the token as `Bearer <token>` or bare, so either form of `authorization` works.
- Leaving `live_search` out of the allowed list keeps Grok from triggering slow scrapes.
- Model names change; override with `XAI_MODEL`.
