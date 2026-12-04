# Deploying EXAMLY (beta)

Backend (Flask) and frontend (React) run as two Render services from `render.yaml`.
Database and PDF storage stay on Supabase.

## 1. Supabase (once)
1. SQL Editor: nothing to run by hand. The `enable_rls_all` migration turns on row level security.
2. Storage: bucket `exam-source-pdfs` must exist and be **private**.
3. Collect: the database URL (Session pooler), `SUPABASE_URL`, the secret key, and the text of `supabase-ca.crt`.

## 2. Render
1. Push the repo to GitHub (private). Never commit `.env` or `supabase-ca.crt`.
2. Render > New > Blueprint > pick the repo. It creates `examly-api` and `examly-web`.
3. `examly-api` environment:
   - `DATABASE_URL` = `postgresql+pg8000://...` (same as your local `.env`)
   - `DB_CA_CERT` = the full text of `supabase-ca.crt` (paste the lines `-----BEGIN CERTIFICATE-----` to `-----END CERTIFICATE-----`)
   - `FRONTEND_ORIGIN` = the `examly-web` address, e.g. `https://examly-web.onrender.com` (no trailing slash)
   - `SUPABASE_URL`, `SUPABASE_SECRET_KEY`, `GEMINI_API_KEY`, `BREVO_API_KEY`, `BREVO_SENDER`, `GOOGLE_CLIENT_ID`, `SENTRY_DSN` (optional)
4. `examly-web` environment:
   - `VITE_API_URL` = `https://<examly-api address>/api`
   - `VITE_CONTACT_EMAIL` = your support email
5. Deploy `examly-api` first (it runs `db upgrade`), then `examly-web`. After changing a `VITE_` value, redeploy `examly-web`.

### Frontend on Vercel instead of Render
Use Vercel for the frontend and keep only `examly-api` on Render (delete the `examly-web` block from `render.yaml`).
1. Vercel > Add New > Project > pick the repo. Root Directory: `frontend`. Framework: Vite (build `npm run build`, output `dist`).
2. Environment variables: `VITE_API_URL` = `https://<examly-api address>/api`, `VITE_CONTACT_EMAIL`.
3. `frontend/vercel.json` makes every path open the app (needed for `/guide`, `/college/login`, page refresh).
4. Set `FRONTEND_ORIGIN` on `examly-api` to the Vercel address (no trailing slash), and add it in Google Cloud as an authorised origin.
5. Changed a `VITE_` value? Redeploy on Vercel.
The Flask backend stays on Render: it needs a long-running server and up to 120 s per request, which Vercel's serverless functions do not suit.

## 3. Google sign-in
Google Cloud Console > Credentials > your OAuth client > Authorised JavaScript origins: add the `examly-web` address.

## 4. GitHub (backup and purge workflows)
Repository secrets: `BACKUP_DATABASE_URL` (plain `postgresql://`), `DATABASE_URL`, `JWT_SECRET_KEY`, `SUPABASE_URL`, `SUPABASE_SECRET_KEY`, `DB_CA_CERT`. Keep the repo private.

## 5. Smoke test
Register a college, verify the email code, upload a logo, create a course and exam, book a slot, publish, join as a student, sit the exam in full screen.

## Notes
- Free Render services sleep after about 15 minutes idle; the first request then takes up to a minute.
- Keep `--workers 1`: rate limits are counted in memory.
- Rollback: Render > Deploys > redeploy a previous build. Migrations only add columns, so older code keeps working.