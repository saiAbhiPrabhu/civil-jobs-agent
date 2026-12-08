# civil-jobs-agent

An hourly civil engineering job finder built on [JobSpy](https://github.com/speedyapply/JobSpy), packaged so AI
agents like **Meta Muse** and **Grok**, or anything else that speaks MCP, OpenAPI or a CLI, can use it.

```
 GitHub Actions (hourly)                         Agents
 ┌──────────────────────────┐                    ┌──────────────────────────────┐
 │ JobSpy → Indeed/LinkedIn │   feed/jobs.json   │ Muse  ── custom connector ─┐ │
 │ 14 role searches         │ ─────────────────▶ │ Grok  ── remote MCP ───────┤ │
 │ + rotating firm sweeps   │  (raw GitHub URL)  │ Grok bot ─ function calls  │ │
 │ classify · dedupe · merge│                    │ Claude/Cursor ─ MCP stdio  │ │
 └──────────────────────────┘                    └────────────────────────────┼─┘
                                                  civiljobs serve: /mcp · /api ◀┘
```

## What it finds
- **Role searches** at any employer: civil, structural, transportation, traffic, water resources, stormwater,
  geotechnical, land development, bridge, EIT, civil designer, construction/field engineer.
- **Firm sweeps** across ~125 civil/AEC firms and contractors (AECOM, Kimley-Horn, HNTB, WSP, Stantec,
  Walter P Moore, KPFF, Terracon, Kiewit, Turner…). Each hourly run sweeps the next 6 firms, so the whole
  list cycles about once a day.
- Every job gets tagged with a **level** (intern / entry / mid / senior), **disciplines**, **season**
  ("Summer 2027"), **employer type** (consulting firm / contractor / public agency) and a **relevance**
  score. That score drops noise like "Software Engineer at AECOM" or "Civil Rights Investigator".
- The same posting found on both Indeed and LinkedIn is merged into one record. Jobs drop out of the
  feed 21 days after they were first seen.

## Quick start

```bash
pip install -e ".[dev]"
civiljobs refresh --mode deep          # scrape now (from your own machine or a GitHub runner)
civiljobs search --level intern --location MD
civiljobs new --hours 24 --discipline structural
civiljobs hiring --level intern        # which companies are hiring civil interns
civiljobs serve --port 8000            # REST at /api, MCP at /mcp, docs at /docs
```

In a terminal the output is a table. When piped, or with `--json`, it's JSON for agents.

## Connect your agents
| Agent | How | Guide |
|---|---|---|
| Meta Muse | Custom connector → your hosted `/mcp` (or the raw feed + CLI, no server) | [docs/MUSE.md](docs/MUSE.md) |
| Grok via the xAI API | Remote MCP → hosted `/mcp`, **or** function calling with no hosting | [docs/GROK.md](docs/GROK.md) |
| Claude Desktop / Cursor / Claude Code | `{"command": "civiljobs", "args": ["mcp"]}` | — |
| Anything HTTP | REST + `/openapi.json` | [docs/DEPLOY.md](docs/DEPLOY.md) |

Muse and Grok both connect from their own cloud. A server that only runs on your laptop isn't reachable
from there, so host `civiljobs serve` (free Render tier, Docker, or a Cloudflare tunnel for testing).
See [docs/DEPLOY.md](docs/DEPLOY.md).

## Tools (same names over MCP, REST operationIds, the CLI and function calling)
`search_jobs` · `get_new_jobs` · `get_job` · `list_target_firms` · `get_hiring_companies` · `feed_status` ·
`live_search`. [AGENTS.md](AGENTS.md) has the parameters and field meanings.

## Customize
- `civiljobs/defaults/searches.yaml`: search terms, locations (add metros like `"Seattle, WA"`), boards,
  hourly/deep settings, retention, relevance threshold.
- `civiljobs/defaults/firms.yaml`: the firm list and aliases. Add the firms you care about.
- Put edited copies in `./config/` or set `CIVILJOBS_CONFIG_DIR` if you'd rather not touch the package.
- The classification rules live in `civiljobs/classify.py` and are all plain regex.

## Layout
```
civiljobs/
  scraper.py     JobSpy wrapper + row → job record
  classify.py    level / discipline / season / employer type / relevance
  firms.py       company-name normalization + firm matching
  refresh.py     plan → scrape → filter → dedupe → merge → write feed/
  service.py     read side: loads feed (file or URL) and answers queries
  tools.py       the 7 agent tools (single source of truth)
  mcp_server.py  FastMCP server (stdio + HTTP)
  server.py      FastAPI REST + MCP mount + bearer auth
  agent.py       function-calling schemas + dispatcher for bots
  cli.py         `civiljobs` command
examples/        Grok function-calling bot, Grok remote-MCP client
.github/workflows/refresh-feed.yml   hourly + daily deep scrape, commits feed/
```

## Tests
`pytest`: 45 tests, all offline, using a fake JobSpy. They cover classification, firm matching, dedupe and
merge, pruning, every interface (in-memory MCP, real HTTP MCP with a token, REST, CLI, function calling)
and host checks.

## Caveats
- JobSpy scrapes public job-board pages. Boards change, rate-limit and sometimes block datacenter IPs.
  Check `feed/status.json` after the first runs. Use it for your own search and respect each site's terms.
- Classification is keyword-based, so expect a few misses. Tune `min_relevance` and the regexes for
  your needs.
