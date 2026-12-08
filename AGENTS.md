# Instructions for AI agents using civil-jobs

This project gives you a civil engineering job feed (scraped hourly from Indeed and LinkedIn with JobSpy,
filtered to civil / structural / transportation / water / geotechnical / land-development / construction
engineering roles, with a curated list of ~125 civil/AEC firms and contractors).

## Ways in (all return the same JSON)
- **MCP**: `https://<host>/mcp` (streamable HTTP, bearer token) or `civiljobs mcp` (stdio).
- **REST**: `GET /api/jobs`, `/api/jobs/new`, `/api/jobs/{id}`, `/api/firms`, `/api/companies/hiring`,
  `/api/status`, `POST /api/live-search`. OpenAPI at `/openapi.json`.
- **CLI**: `civiljobs <cmd> --json`, or `civiljobs call <tool> '<json args>'` for any tool.
- **Raw feed**: `feed/jobs.json` (all jobs), `feed/new.json` (last run's new jobs).

## Tools
| Tool | Use it for |
|---|---|
| `search_jobs` | Main search over the cached feed. Filters: `query`, `levels`, `disciplines`, `location` (city, state name or code), `company`, `target_firms_only`, `employer_types`, `remote_only`, `season`, `seen_within_hours`, `limit`, `offset`. |
| `get_new_jobs` | "What's new?" — jobs first seen in the last `hours` (1 = hourly check, 24 = daily digest). |
| `get_job` | Full record (description snippet, salary, sources) for one `id`. |
| `list_target_firms` | The curated firm list with open-job counts (`hiring_only`, `category`). |
| `get_hiring_companies` | Companies ranked by open civil roles; finds firms not on the curated list. |
| `feed_status` | Feed age, counts, last scrape errors. Check this if results look empty. |
| `live_search` | Scrape right now. Slow (10-60 s) and may be rate-limited; use only when the feed lacks something. |

## Field meanings
- `level`: `intern` (incl. co-op) · `entry` (EIT, Engineer I, new grad, 0-2 yrs) · `mid` · `senior` · `unspecified`.
- `disciplines`: `structural`, `transportation`, `water`, `geotechnical`, `environmental`, `land_development`,
  `construction`, `surveying`, `municipal`, `general_civil`.
- `employer_type`: `consulting_firm`, `contractor`, `public_agency`, `other`. `target_firm` is set when the
  company is on the curated list.
- `first_seen` (UTC) is when this tool first saw the posting; `date_posted` is the job board's date and may be null.
- `season` like `"Summer 2027"` when the title or description states one.

## Good habits
- Start with `search_jobs`; paginate with `next_offset`.
- Always give the user the `apply_url`.
- If the feed is older than ~3 hours (`feed_status.feed_generated_at`), say so.
- Classification is keyword-based: when a title is ambiguous, call `get_job` and read the snippet before
  making strong claims.
