# Connecting Meta Muse

Muse runs on its own cloud computer and adds outside services through a **Custom Connector**: you send it
one message naming the service and its entry point, it asks how to connect and authenticate, tests every
tool, and saves a reusable skill. There is no "add MCP server" setting — you do it in chat.

Muse's VM can't see your laptop, so pick one of these entry points:

| Option | What Muse connects to | Needs hosting? | Best for |
|---|---|---|---|
| **A. Hosted MCP** (recommended) | `https://<your-host>/mcp` | Yes (Render/Railway/Fly or a tunnel) | Cleanest: real tools, typed params |
| **B. Feed + CLI** | your public `feed/jobs.json` + `pip install` of this repo | No | Zero infrastructure |

## Option A — hosted MCP server

1. Deploy the server (see [DEPLOY.md](DEPLOY.md)) with `CIVILJOBS_API_TOKEN` and `CIVILJOBS_FEED_URL` set.
2. Paste this into a new Muse chat (fill in the URL):

```text
Build a custom integration to my Civil Jobs MCP server.
- Entry point: https://YOUR-HOST/mcp  (MCP over streamable HTTP)
- Auth: bearer token in the Authorization header. Ask me for it through the secure credential prompt.
- It is read-only. Tools: search_jobs, get_new_jobs, get_job, list_target_firms, get_hiring_companies,
  feed_status, live_search (live_search is slow - only use it when the cached feed has nothing).
Connect to it, list the tools, test each one end to end (e.g. search_jobs with levels=["intern"],
get_new_jobs with hours=24, list_target_firms with hiring_only=true), show me the results, then save it as a
reusable skill called "civil-jobs". Use that skill whenever I ask about civil, structural, transportation,
water, geotechnical or construction engineering jobs or internships, and always include apply links.
```

3. Enter the token when Muse prompts for it, and set the connector's approval policy to **read-only**.
4. Try it in a fresh conversation: *"Any new structural internships in Maryland since yesterday?"*

## Option B — no server

Make the repo public (or otherwise expose `feed/jobs.json`), then paste:

```text
Build a custom integration for my civil engineering job feed. No auth needed.
- Data: https://raw.githubusercontent.com/YOU/REPO/main/feed/jobs.json (refreshed hourly; JSON with a
  "jobs" array; each job has title, company, location, level, disciplines, season, employer_type,
  target_firm, first_seen, apply_url).
- Optional CLI on your VM: pip install git+https://github.com/YOU/REPO
  then: civiljobs --feed <the URL above> search --level intern --location TX --json
        civiljobs --feed <URL> new --hours 24 --json
        civiljobs --feed <URL> call get_hiring_companies '{"levels":["intern"]}'
Test it, show me today's newest internships, and save it as a reusable skill called "civil-jobs" for any
question about civil engineering jobs. Always include apply links.
```

## Tips

- Ask for digests in plain language: *"Every morning, give me civil internships first seen in the last 24h at
  firms on my list."* (Whether Muse can run that on a schedule depends on Muse's own features.)
- If Muse picks the wrong tool, tell it: *"use the civil-jobs skill"*.
- Meta doesn't review custom connectors; this one is read-only and only returns job postings.
