# Monitoring Asset Wellness — UBP Bukittinggi

React (Vite) frontend and FastAPI backend in one Vercel project. Data lives in PostgreSQL (Supabase), schema managed with Alembic. Uploaded workbooks are stored in Supabase Storage.

## Roles

| Role | Dashboard and exports | Upload workbook, upload history | Users, audit log |
| --- | --- | --- | --- |
| admin | yes | yes | yes |
| uploader | yes | yes | no |
| viewer | yes | no | no |

Every API action is written to `audit_logs`: logins (including failures), logouts, dashboard views, exports, uploads, file downloads, user changes and audit-log views.

## Data flow

An uploader sends `CHECK DATA.xlsx` with a snapshot date. The file is stored, parsed by `backend/workbook.py` and saved as a snapshot in normalized tables (`maximo_assets`, `unit_assets`, `forced_outages`, `service_requests`, `data_issues`). The latest snapshot date is what the dashboard shows, so a successful upload goes live immediately. Uploading a date that already exists replaces that snapshot. Wellness history is built from all snapshots up to the selected one.

The parser reproduces the bundled 2 December 2026 snapshot exactly from the source workbook (SHA-256 ff1808fa601495969e396f1090d1acac7115d4b76f9163d8e3ff374928f9a31b). Verify after deployment: the summary shows 15 red, 46 yellow and 1,351 green (1,412 valid); the FO page shows 35 events before filtering.

## Supabase setup

1. Create a project. Under Storage, create a **private** bucket named `uploads`.
2. Connection strings (Project Settings → Database → Connect):
   - Vercel runtime: **transaction pooler**, port 6543, with `?sslmode=require`.
   - Migrations and CLI: **session pooler**, port 5432.
3. The migration enables row-level security on every table with no policies, so the public anon key cannot read anything through Supabase's Data API. The app connects as the table owner and is not affected.

## First deployment

From your machine, with the session pooler URL as `DATABASE_URL` in `.env` (Python 3.10+):

```sh
pip install -r requirements.txt
alembic upgrade head
python -m backend.manage create-user <username> --role admin --full-name "<name>"
python -m backend.manage import-seed   # optional: load the 2 Dec 2026 snapshot
```

Then import the repository in Vercel (root directory with `package.json` and `vercel.json`). Set these environment variables for Production (and Preview, preferably with a separate database):

| Variable | Value |
| --- | --- |
| DATABASE_URL | Transaction pooler URL (port 6543) |
| JWT_SECRET | Random string, at least 32 characters |
| USE_SUPABASE_STORAGE | `true` |
| SUPABASE_URL | `https://<ref>.supabase.co` (without `/rest/v1`) |
| SUPABASE_SECRET_KEY | Secret key (`sb_secret_...`); server-side only, never `VITE_` |
| SUPABASE_STORAGE_BUCKET | Optional, defaults to `uploads` |

Run `alembic upgrade head` against Supabase before deploying any change that adds a migration. Vercel does not run migrations.

Uploads are limited to 4 MB (Vercel's request body limit is 4.5 MB). The sample workbook is 1 MB and is processed in about a second.

## Local development

```sh
cp .env.example .env   # set JWT_SECRET
docker compose up --build
docker compose exec api python -m backend.manage create-user admin --role admin
docker compose exec api python -m backend.manage import-seed
```

Open http://localhost:8080 (override with `WEB_PORT`). The API container runs migrations on start. Without `DATABASE_URL` it uses the bundled Postgres; unless `USE_SUPABASE_STORAGE=true`, uploads are stored in a Docker volume. Reset everything with `docker compose down -v`.

For frontend work, `npm run dev` proxies `/api` to `localhost:8000`.

## Tests

```sh
pip install -r requirements-dev.txt
TEST_DATABASE_URL=postgresql://postgres:postgres@localhost:5432/aw_test pytest
```

`TEST_DATABASE_URL` must point to a throwaway database; the API tests drop and recreate its `public` schema. Set `WORKBOOK_PATH` to the 2 December `CHECK DATA.xlsx` to also run the parser regression test against the bundled seed.

## Schema changes

Edit `backend/models.py`, then `alembic revision --autogenerate -m "<change>"`, review the generated file in `migrations/versions/`, and run `alembic upgrade head`.

The seed in `seed/` contains real operational records; keep the repository private.
