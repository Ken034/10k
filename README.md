# SEC Financial Analyst Agent

An agentic web app for Mulerun that monitors SEC EDGAR for new 10-K and 20-F filings and provides AI-powered qualitative + quantitative analysis for any US-listed ticker.

## Features

- **Dark-themed professional UI** with ticker search and a "10-K / 20-F released this week" feed.
- **Qualitative analysis** via Qwen LLM:
  - History & development of the company.
  - Business description by segment.
  - MD&A operating-factor analysis with financial evidence.
- **Quantitative analysis** — 15 years of audited financials pulled directly from SEC EDGAR, validated with Pydantic, color-coded green/red.
- **Industry routing** — regular companies vs. banking/insurance use separate financial templates.
- **CAGR summary** — 5/10/15-year compound growth.
- **One-page equity report** — Value Line-style layout with 10-year record, projections, own 1–5 rating and print/PDF view (no Value Line marks or rankings are used).
- **Competitive landscape** — `GET /api/company/{ticker}/peers` returns the subject plus up to 8 peers with the same industry and similar revenue, shown below the report as a table (subject highlighted, click-through to peer reports) and a growth-vs-margin scatter. Peers can be swapped for the session from the UI.
- **Filing email alerts** — passwordless magic-link sign-in, a watchlist, SEC/HKEX/CNINFO filing watching (10-K, 20-F and 10-Q for US names), and an email with the one-page report attached as a PDF. A dry-run mailer writes `.eml` files locally, so the full loop can be exercised without mail credentials.
- **Background pre-fetch** — caches S&P 500 companies daily.
- **PostgreSQL storage** with analyst-friendly views.

## Tech Stack

- Backend: Python 3.11+, FastAPI, SQLAlchemy 2 (async), asyncpg, Pydantic v2, APScheduler, OpenAI client for Qwen.
- Frontend: React 18, Tailwind CSS, Vite, react-markdown.
- Data: SEC EDGAR API (`data.sec.gov`).
- Database: PostgreSQL 15.
- Deployment: Single Docker container.

## Quick Start (Local)

1. Copy environment file and fill in your values:
   ```bash
   cp .env.example .env
   ```

2. Update `.env`:
   - `SEC_USER_AGENT` — your name and email (required by SEC).
   - `QWEN_BASE_URL` — your DashScope / ModelStudio endpoint.
   - `QWEN_API_KEY` — your API key.
   - `QWEN_MODEL` — model/deployment name (default: `qwen-plus`).

3. Start with Docker Compose:
   ```bash
   docker-compose up --build
   ```

4. Open http://localhost:8000.

## Manual Development

### Backend

```bash
python -m venv .venv
source .venv/bin/activate  # or .venv\Scripts\activate on Windows
pip install -r backend/requirements.txt
cd backend
DATABASE_URL="postgresql+asyncpg://postgres:postgres@localhost:5432/sec_analyst" uvicorn app.main:app --reload
```

### Frontend

```bash
cd frontend
npm install
npm run dev
```

The Vite dev server proxies `/api` to `http://localhost:8000`.

## Email subscriptions and annual-filing alerts

### How it works

1. **Sign in** with an email address only. `POST /api/auth/request-link` stores a
   SHA-256 hash of a single-use token (15-minute TTL, 3 requests per 10 minutes)
   and emails a link to `GET /api/auth/verify?token=…`. A successful verify sets
   an httpOnly session cookie and redirects to `/watchlist`.
2. **Follow companies** from the company page or one-page report. Watchlist rows
   are unique per user and ticker, and store the market (`US`/`HK`/`CN`) plus the
   company name.
3. **Watch filings.** A daily APScheduler job (default 06:00) polls every distinct
   watchlisted ticker:
   - US: SEC submissions JSON, `10-K`, `20-F` and `10-Q`
   - HK: HKEXnews "Annual Results" announcement search
   - CN: CNINFO annual-report category

   Found filings are stored in `filing_events`, unique per
   market/ticker/form/fiscal period.
4. **Notify.** For each new filing with active subscribers, the backend
   builds the report payload, renders the one-page PDF, and emails it with the
   original filing link and a one-click unsubscribe link. A unique constraint on
   `notifications(user_id, ticker, fiscal_period)` guarantees at most one email
   per user, company and fiscal period, even across retries.
5. **Unsubscribe.** Every alert contains an HMAC-signed
   `GET /api/unsubscribe?token=…` link. It removes only that company from the
   user's watchlist and returns a dark-themed confirmation page.

### Mail modes

Set `MAILER` to one of:

| Mode | What it does | Required settings |
| --- | --- | --- |
| `dryrun` (default) | Writes a complete `.eml` file to `MAIL_DRYRUN_DIR` (default `backend/outbox`) | none |
| `smtp` | Sends through SMTP, STARTTLS by default, implicit TLS on port 465 | `SMTP_HOST`, `SMTP_PORT`, `SMTP_USERNAME`, `SMTP_PASSWORD`, `SMTP_USE_TLS` |
| `resend` | Sends through the Resend HTTP API with base64 attachments | `RESEND_API_KEY`, verified `MAIL_FROM` domain |

For cross-site deployments (Vercel frontend → Render/Railway API), cookies need
`COOKIE_SECURE=true` and `COOKIE_SAMESITE=none`, and the frontend origin must be
listed in `FRONTEND_ORIGINS`. `SESSION_SECRET` and `UNSUBSCRIBE_SECRET` should be
long random strings in production.

### Run the watcher once (dry run)

```bash
cd backend
MAILER=dryrun python -m app.jobs.watch_filings --once --days 365
```

`--days` overrides `WATCHER_LOOKBACK_DAYS`. The command prints the new filings
and notification summary as JSON. Open the generated `.eml` files in
`backend/outbox` (or `MAIL_DRYRUN_DIR`) to inspect the email and the attached
`TICKER-FY-report.pdf`.

The server-side PDF uses Chromium when available (set `CHROMIUM_BIN` or install
`chromium`/`google-chrome` on `PATH`). If no browser is found, a minimal
one-page text PDF is generated so alerts still carry a valid attachment.

### Relevant environment variables

| Variable | Purpose |
| --- | --- |
| `DATABASE_URL` | PostgreSQL (`postgresql+asyncpg://…`) or SQLite (`sqlite+aiosqlite:///…`) |
| `SEC_USER_AGENT` | Descriptive SEC contact string; required for SEC requests |
| `FRONTEND_BASE_URL` | Public frontend URL used in report/unsubscribe links |
| `API_BASE_URL` | Public API URL used in magic-link and unsubscribe links |
| `FRONTEND_ORIGINS` | Comma-separated CORS origins allowed to send cookies |
| `SESSION_SECRET` / `UNSUBSCRIBE_SECRET` | Token signing secrets |
| `COOKIE_SECURE` / `COOKIE_SAMESITE` | Session cookie flags |
| `MAILER`, `MAIL_FROM`, `MAIL_DRYRUN_DIR` | Mail mode and sender |
| `SMTP_*` or `RESEND_API_KEY` | Real delivery credentials |
| `WATCHER_ENABLED`, `WATCHER_HOUR`, `WATCHER_LOOKBACK_DAYS` | Daily watcher schedule and window |
| `CHROMIUM_BIN` | Optional path to a Chromium/Chrome binary |
| `CRON_TOKEN` | Shared secret required by `POST /api/jobs/weekly-screen` |
| `FEED_EXPLORATION_RATIO` | Share of feed slots reserved for unseen topics (default `0.18`) |
| `ANON_COOKIE_NAME` | Cookie that keeps an anonymous feed profile stable |

## Failure stories, long reads, founders and the feed

Content lives in `backend/content/` as sourced JSON; word counts and reading
times are computed at load time.

- `GET /api/stories/today`, `GET /api/stories`, `GET /api/stories/{slug}` — 20
  short post-mortems. Today's pick rotates deterministically by UTC date, so it
  is stable for every reader during the day.
- `GET /api/articles`, `GET /api/articles/{slug}` — six 800–1200 word case
  studies with sections and sources.
- `GET /api/founders`, `GET /api/founders/{slug}` — six founder profiles.
- `GET /api/feed?limit=&cursor=` — ranked reading feed. Ranking uses tag
  affinity from views/clicks/saves with a 14-day half-life, recency, type
  priors, about 18% exploration and a seven-day seen-item dedupe. The cursor is
  a snapshot offset, so paging is stable and never repeats a card.
- `GET/PUT /api/feed/interests` — five topic chips (`fraud`, `retail`,
  `founder`, `deep-value`, `filings`); the selection is stored on a signed-in
  user or an anonymous profile cookie.
- `POST /api/feed/events` — `impression`, `view`, `click` or `save` events used
  by the affinity model.

The frontend exposes `/stories`, `/stories/:slug`, `/articles/:slug`,
`/founders/:slug` and `/value-radar`, plus the feed on the home page with topic
chips and load-more.

## Weekly value screen and digest

`GET /api/screener/pe-value` screens the cached US/HK/CN universe for
`0 < P/E < 3`, positive net income and debt-to-equity of at most 0.5 (a
net-debt/market-cap fallback is used when statement debt is unavailable). Banks,
insurers and funds are excluded, price must be positive, and a market-specific
size floor applies. Each row carries a short leverage note.

- `GET /api/screener/pe-value/weekly?week=YYYY-Www&format=json|html` returns the
  stored snapshot for an ISO week. The current week is generated on first read;
  past weeks return 404.
- `POST /api/jobs/weekly-screen` with header `X-Cron-Token` snapshots the week
  and sends the digest through the configured mailer. A missing or wrong token
  returns 401 and an unset `CRON_TOKEN` returns 503. The digest is idempotent
  per week.

### Scheduled jobs

```bash
# Monday 07:00 UTC — weekly screen snapshot + digest
curl -fsS -X POST "https://<api-host>/api/jobs/weekly-screen" \
  -H "X-Cron-Token: $CRON_TOKEN"

# Daily 06:00 UTC — watchlists and filing alerts (10-K/20-F/10-Q for US names)
cd backend && MAILER=dryrun python -m app.jobs.watch_filings --once --days 365
```

The in-process APScheduler runs the filing watcher when
`WATCHER_ENABLED=true`. Point a Render cron job (or any scheduler) at the curl
command for the weekly digest. Both paths respect `MAILER`; `dryrun` writes
`.eml` files and never contacts an SMTP server.

## Peer comparison (competitive landscape)

`GET /api/company/{ticker}/peers?limit=6&extra=MSFT` returns the subject row plus
4–8 peer rows. Each row has `ticker`, `name`, `market`, `market_cap` (USD
millions), `revenue` and `revenue_fy` (latest fiscal year, USD millions),
`revenue_growth_pct`, `net_margin_pct`, `roe_pct`, `pe`, rating 1–5 and
`report_url`. The response also carries `selection` metadata: industry key and
label, source (`sic`, `akshare` or `sector_bucket`), subject market,
`cross_market_used`, candidate count and ranking notes.

Selection rules:

- Same market first. US industry comes from the SEC SIC code; HK/CN uses the
  AKShare industry label, falling back to a coarse sector bucket.
- Candidates are ranked by log-distance of latest annual revenue to the subject;
  market cap is used only when revenue is unavailable.
- The subject and tickers without usable financial statements are excluded;
  peers whose latest revenue year is more than two years old are dropped.
- Cross-market peers (HK → CN → US, or CN → HK → US) are added only when fewer
  than 4 local peers are available, and are flagged `cross_market: true`.
- Partial data stays `null` (never estimated). If the newest fiscal period looks
  truncated (revenue below 55% of the adjacent prior year), the prior full year
  is used and `revenue_partial_period` is set.
- Results are cached in-process for 24 hours. A peer added with `extra=` is
  marked `selection_reason: "user-added"` and lasts for that response only.

## Production deployment (Render + Vercel)

The repo ships `render.yaml` for the API and `frontend/vercel.json` for the SPA.
The frontend is hosted at `https://www.comlb29.com`; the API must be a separate
public HTTPS origin because Vercel only serves static assets.

### 1. Backend on Render

Either apply the blueprint (`New > Blueprint`, point at the repo) or create a Web
Service manually with these exact settings:

| Setting | Value |
| --- | --- |
| Runtime | Python 3.11 |
| Region | Oregon (or nearest) |
| Build command | `cd backend && pip install -r requirements.txt` |
| Start command | `cd backend && uvicorn app.main:app --host 0.0.0.0 --port $PORT` |
| Health check path | `/api/health` |

Environment variables (Render dashboard > Environment):

| Variable | Example / notes |
| --- | --- |
| `DATABASE_URL` | `postgresql+asyncpg://USER:PASSWORD@HOST/DB?ssl=require` (Neon/Supabase; plain Postgres also works) |
| `SEC_USER_AGENT` | `COMLB Research you@example.com` — SEC requires a real contact |
| `ENVIRONMENT` | `production` |
| `PREFETCH_ENABLED` | `false` (the S&P 500 prefetch is slow and not needed on a free instance) |
| `WATCHER_ENABLED` | `false` on the web service; run the watcher as a cron job (below) |
| `FRONTEND_BASE_URL` | `https://www.comlb29.com` |
| `API_BASE_URL` | `https://sec-analyst-api.onrender.com` (your Render URL) |
| `FRONTEND_ORIGINS` | `https://www.comlb29.com,https://comlb29.com` |
| `SESSION_SECRET` | 48-byte random string |
| `UNSUBSCRIBE_SECRET` | 48-byte random string |
| `COOKIE_SECURE` | `true` |
| `COOKIE_SAMESITE` | `none` (required for Vercel → Render cookies) |
| `MAILER` | `smtp` or `resend` |
| `MAIL_FROM` | verified sender, e.g. `COMLB Reports <reports@comlb29.com>` |
| `SMTP_*` or `RESEND_API_KEY` | credentials for the chosen mailer |
| `CHROMIUM_BIN` | optional; without Chromium the PDF falls back to a text page |

Generate secrets with
`python -c "import secrets; print(secrets.token_urlsafe(48))"`.

The app creates tables on startup (`init_db`). First boot on a fresh Render
instance installs dependencies and may take a few minutes; the free plan sleeps
after inactivity, so the first request can take ~30–50 s. The frontend calls
`/api/health` on load to wake it.

### 2. Frontend on Vercel

The Vercel project root is `frontend/`. Build with `npm run build`, output `dist`,
framework preset Vite. Change the production env var:

```
VITE_API_BASE = https://sec-analyst-api.onrender.com
```

Redeploy after changing it (Vite inlines the value at build time). `vercel.json`
already rewrites unknown paths to `index.html`, so deep links such as
`/company/AAPL/report` work on refresh.

### 3. Watcher outside the web service

The daily filing watcher must run in a process that stays alive, or as a
scheduled job. Two supported options:

- **Render Cron Job (paid instance recommended).** Same repo, build command
  `cd backend && pip install -r requirements.txt`, command
  `cd backend && python -m app.jobs.watch_filings --once --days 30`, and the same
  environment variables as the web service (at minimum `DATABASE_URL`,
  `SEC_USER_AGENT`, `FRONTEND_BASE_URL`, `API_BASE_URL`, secrets and mailer
  settings). Schedule daily, e.g. `0 6 * * *` UTC.
- **Any external scheduler** (GitHub Actions, cron on a VM) with Python 3.11:
  install `backend/requirements.txt`, export the same env vars, then run
  `python -m app.jobs.watch_filings --once --days 30`.

Run it once manually to verify delivery:

```bash
cd backend
MAILER=dryrun python -m app.jobs.watch_filings --once --days 365
```

Both the web service and the cron job must use the same PostgreSQL database;
SQLite files on Render are ephemeral and not shared.

### Smoke test

```bash
curl -s https://YOUR-API.onrender.com/api/health
curl -s "https://YOUR-API.onrender.com/api/company/AAPL/peers?limit=6" | head -c 400
```

Open `https://www.comlb29.com/company/AAPL/report`, confirm the one-pager,
"Competitive landscape" table and *Follow annual report* button.

## Known limitations and licensing

- **Data sources.** US fundamentals come from SEC EDGAR XBRL; quotes and some
  ratios from Yahoo Finance via `yfinance` (unofficial); HK/CN fundamentals and
  industry labels from AKShare (HKEX/CNINFO/Eastmoney). These sources are used
  for personal research only. Redistribution or commercial use may require
  separate licences; check each provider's terms before shipping to end users.
- **Not investment advice.** Ratings (1 = Top Pick … 5 = Avoid) are COMLB's own
  model output derived from projected total return; they are not Value Line's
  Timeliness or Safety rankings. Projections and target ranges are estimates.
- **Peer heuristic.** Industry grouping uses SEC SIC ranges or AKShare labels,
  then revenue proximity. It is a convenience screen, not a GICS classification.
  Cross-market peers are flagged and only used to fill a short local list.
- **Partial data.** Missing statements, market caps or ratios remain blank rather
  than estimated. Recent fiscal periods can be provisional; the payload exposes
  `revenue_partial_period`.
- **Caching.** Peer and report caches are in-process with a 24-hour TTL, so they
  reset on deploy and are not shared across multiple Render instances.
- **Free-tier behaviour.** Cold starts and AKShare/Eastmoney rate limits can make
  the first peer request slow (several seconds) or fail; the endpoint returns
  partial rows rather than failing the whole page.
- **Email.** Dry-run mode writes `.eml` files and sends nothing. Real delivery
  needs a verified sender/domain; magic links and unsubscribe URLs must use the
  public `API_BASE_URL`.

## Data Sources & Reliability

- US financials come from the `data.sec.gov` XBRL Company Facts API; HK/CN
  financials come from AKShare (HKEX/CNINFO/Eastmoney); quotes and fallback
  ratios come from Yahoo Finance via `yfinance`.
- Metrics are validated with Pydantic before storage/display.
- Missing data is shown as gray/blank rather than estimated, including peer
  metrics and cross-market rows.
- "Long-term debt" is defined as short-term debt + long-term debt/loan, per user specification.

## Notes

- SEC EDGAR requires a descriptive `User-Agent` header.
- The free SEC API is rate-limited; the app uses polite delays.
- LLM qualitative analysis depends on the configured Qwen endpoint.
