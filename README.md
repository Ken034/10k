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
- **Annual-report email alerts** — passwordless magic-link sign-in, a watchlist, SEC/HKEX/CNINFO filing watching, and an email with the one-page report attached as a PDF. A dry-run mailer writes `.eml` files locally, so the full loop can be exercised without mail credentials.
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
   - US: SEC submissions JSON, `10-K` and `20-F`
   - HK: HKEXnews "Annual Results" announcement search
   - CN: CNINFO annual-report category

   Found filings are stored in `filing_events`, unique per
   market/ticker/form/fiscal period.
4. **Notify.** For each new annual filing with active subscribers, the backend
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

## Deploying on Mulerun

1. Build the Docker image:
   ```bash
   docker build -t sec-analyst:latest .
   ```

2. Push to your container registry (Docker Hub, GitHub Container Registry, etc.).

3. On Mulerun, create a new VM/app and configure environment variables from `.env`.

4. Run the container, exposing port `8000`.

5. Mulerun should serve the app at the VM's public URL.

## Data Sources & Reliability

- All financial numbers come from `data.sec.gov` XBRL Company Facts API.
- Metrics are validated with Pydantic before storage/display.
- Missing XBRL data is shown as gray/blank rather than estimated.
- "Long-term debt" is defined as short-term debt + long-term debt/loan, per user specification.

## Notes

- SEC EDGAR requires a descriptive `User-Agent` header.
- The free SEC API is rate-limited; the app uses polite delays.
- LLM qualitative analysis depends on the configured Qwen endpoint.
