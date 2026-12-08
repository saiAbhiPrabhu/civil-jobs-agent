# Deploying

There are two moving parts:

1. **The scraper** — a GitHub Action runs JobSpy every hour and commits `feed/` (free, no server).
2. **The agent server** — `civiljobs serve` (REST + MCP at `/mcp`). It just reads the feed, so it can live on a
   tiny free instance. Only needed for Muse option A and Grok remote MCP.

## 1. Hourly scraper on GitHub Actions

1. Create a GitHub repo and push this folder to it.
2. Settings → Actions → General → Workflow permissions → **Read and write**.
3. Actions tab → *Refresh civil jobs feed* → **Run workflow** (mode `deep` for a big first fill).
4. After that it runs at :17 every hour, plus a deep catch-up at 09:43 UTC.

Your feed URL is then:
`https://raw.githubusercontent.com/<you>/<repo>/main/feed/jobs.json` (also `new.json`, `jobs.csv`, `README.md`).

Things to know
- Public repos get Actions minutes free. In a private repo, hourly runs can use up the free monthly
  minutes — switch the cron to every 2-3 hours (`17 */2 * * *`) if that happens.
- JobSpy scrapes from GitHub's datacenter IPs. Indeed is usually fine; LinkedIn sometimes rate-limits
  (429). Failures are logged in `feed/status.json` and the run still saves whatever succeeded.
- Edit what is searched in `civiljobs/defaults/searches.yaml` and the firm list in
  `civiljobs/defaults/firms.yaml` (or copy them to `config/` at the repo root and edit there).

## 2. The agent server

Generate a token: `python -c "import secrets; print(secrets.token_urlsafe(32))"`

### Option: Render (free tier, uses `render.yaml`)
New → Blueprint → pick the repo. Set `CIVILJOBS_FEED_URL` to the raw feed URL. Render generates
`CIVILJOBS_API_TOKEN` (copy it from the dashboard). MCP endpoint: `https://<service>.onrender.com/mcp`.
Free instances sleep when idle, so the first call after a while takes a few extra seconds.

### Option: any Docker host (Railway, Fly.io, a VPS)
```bash
docker build -t civil-jobs .
docker run -p 8000:8000 \
  -e CIVILJOBS_API_TOKEN=... \
  -e CIVILJOBS_FEED_URL=https://raw.githubusercontent.com/<you>/<repo>/main/feed/jobs.json \
  civil-jobs
```

### Option: your laptop + a tunnel (quick testing)
```bash
pip install -e .
CIVILJOBS_API_TOKEN=... CIVILJOBS_FEED_URL=... civiljobs serve --port 8000
cloudflared tunnel --url http://localhost:8000     # prints https://<random>.trycloudflare.com
```
Use `https://<random>.trycloudflare.com/mcp` as the MCP URL. It only works while your laptop is on.

### Check it
```bash
curl https://YOUR-HOST/health
curl -H "Authorization: Bearer $TOKEN" "https://YOUR-HOST/api/jobs?levels=intern&limit=3"
```
Interactive REST docs: `https://YOUR-HOST/docs` (send the token with the Authorize button).

## Security notes
- Always set `CIVILJOBS_API_TOKEN` on a public host. Without it the server is open and only accepts
  localhost or common tunnel/PaaS host names.
- Every tool is read-only. `live_search` triggers a scrape from the server's IP; it is disabled in
  `render.yaml` (`CIVILJOBS_ALLOW_LIVE=0`) and can be turned on if you want it.
