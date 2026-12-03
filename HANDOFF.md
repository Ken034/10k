# Handoff — steps that need your accounts

The code is committed locally on `feat/report-page`. Everything below requires
your GitHub, Render, Vercel or mail account; none of it was done from the
sandbox.

## 1. Push the branch to GitHub

No remote write was made. From your own machine, in the repo:

```bash
gh auth login --hostname github.com --web --git-protocol https
gh auth setup-git --hostname github.com
git push -u origin feat/report-page
```

Or add the remote over SSH and `git push -u origin feat/report-page`. Then open a
PR into `main` if you want a review before deploy.

What is in the branch (three commits on top of the existing app):

- `f2ec52e` one-page equity report endpoint and frontend
- `d1f944d` annual-filing email subscription loop
- the phase-3 commit with peer comparison, README runbook and this file

## 2. Database (Neon or any Postgres)

1. Create the database and copy the **pooled** connection string.
2. Convert the scheme to `postgresql+asyncpg://` and append `?ssl=require`
   (Neon shows `?sslmode=require`; use `ssl` for asyncpg).
3. Keep it for `DATABASE_URL` in Render. Tables are created on first boot.

## 3. Render backend

1. Render dashboard → **New → Blueprint**, select the repo (uses `render.yaml`),
   or create a Web Service manually with the settings in README
   (“Production deployment → 1. Backend on Render”).
2. Set every secret in the dashboard (they are `sync: false` in the blueprint):
   `DATABASE_URL`, `SEC_USER_AGENT`, `SESSION_SECRET`, `UNSUBSCRIBE_SECRET`,
   the mail credentials, and `API_BASE_URL` once you know the Render URL.
3. Set `COOKIE_SECURE=true`, `COOKIE_SAMESITE=none`,
   `FRONTEND_ORIGINS=https://www.comlb29.com,https://comlb29.com`.
4. Deploy, then check `https://YOUR-API.onrender.com/api/health` returns 200.

Free instances sleep. Either accept the cold start (the frontend warms
`/api/health` on load) or use a paid instance before relying on the watcher.

## 4. Vercel frontend

1. Project settings → Environment Variables → set
   `VITE_API_BASE=https://YOUR-API.onrender.com` for Production (and Preview if
   wanted).
2. **Redeploy**; Vite bakes the value at build time, so an env change alone does
   nothing until the next build.
3. Confirm deep links work on refresh (`/company/AAPL/report`,
   `/watchlist`); `frontend/vercel.json` supplies the SPA rewrite.
4. If you move from `www.comlb29.com` to another domain, update
   `FRONTEND_BASE_URL`, `FRONTEND_ORIGINS` and the Vercel domain.

## 5. Mail credentials

1. Pick SMTP or Resend and verify the sending domain/sender.
2. In Render set `MAILER=smtp` (or `resend`), `MAIL_FROM`, and the matching
   `SMTP_*` values or `RESEND_API_KEY`.
3. Request a magic link from the deployed site and confirm the email link
   returns to the frontend and sets the session cookie.
4. Follow one company, then run the watcher manually (below) and confirm the
   alert arrives with the one-page PDF.

## 6. Filing watcher

The watcher must not live in the free sleeping web service. Create a Render
Cron Job (same repo) with command:

```bash
cd backend && python -m app.jobs.watch_filings --once --days 30
```

Use the same `DATABASE_URL`, `SEC_USER_AGENT`, `FRONTEND_BASE_URL`,
`API_BASE_URL`, secrets and mail settings. Schedule daily at 06:00 UTC. Any
external cron/GitHub Action with Python 3.11 and `backend/requirements.txt` works
too; it must point at the same Postgres database.

## 7. Custom domain (optional)

- Add the domain in Vercel for the frontend.
- Add an API subdomain (e.g. `api.comlb29.com`) in Render and update
  `VITE_API_BASE` in Vercel, plus `API_BASE_URL` / `FRONTEND_ORIGINS` in Render.
- Redeploy the frontend after changing `VITE_API_BASE`.

## 8. Final checks after deploy

```bash
curl -s https://YOUR-API.onrender.com/api/health
curl -s "https://YOUR-API.onrender.com/api/company/AAPL/peers?limit=6" | head -c 400
```

- `/company/AAPL/report` shows the one-pager and “Competitive landscape”.
- `/company/0700.HK/report` shows HK peers and the scatter.
- Print/PDF hides the landscape section (it has `report-no-print`).
- Sign-in, watchlist add/remove and unsubscribe links work on the real domain.
