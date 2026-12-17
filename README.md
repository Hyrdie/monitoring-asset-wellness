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

An uploader sends the Database for Dashboard Asset Wellness workbook (`.xlsx` or `.xls`) with a snapshot date in three steps: `POST /api/uploads` registers it and returns a signed Supabase Storage URL, the browser `PUT`s the file straight to that URL (so Vercel's 4.5 MB request limit does not apply), and `POST /api/uploads/{id}/complete` reads the stored file back. Without Supabase the URL points at the API itself. The file is then parsed by `backend/workbook.py` and saved as a snapshot in normalized tables (`maximo_assets`, `unit_assets`, `work_orders`, `data_issues`). The latest snapshot date is what the dashboard shows, so a successful upload goes live immediately. Uploading a date that already exists replaces that snapshot. Wellness history is built from all snapshots up to the selected one.

The same upload also accepts a List of Assets on its own, such as MAXIMO's export after an Engineering Judgement meeting (an HTML table saved as `.xls`, or a one-sheet workbook). It replaces the MAXIMO data (Last Wellness, Judgement, ACR/MPI, Rekomendasi Program, Install Date) and keeps the unit sheets and work orders of the latest snapshot on or before the chosen date, saving the result as a new snapshot.

## Supabase setup

1. Create a project. Under Storage, create a **private** bucket named `uploads`. If you restrict its allowed MIME types, include `application/vnd.openxmlformats-officedocument.spreadsheetml.sheet`, `application/vnd.ms-excel` and `application/octet-stream`.
2. Connection strings (Project Settings → Database → Connect):
   - Vercel runtime: **transaction pooler**, port 6543, with `?sslmode=require`.
4. Keep Vercel functions in the same region as the database: `vercel.json` pins them to `syd1` because the project is in `ap-southeast-2` (Sydney). Change both together.
   - Migrations and CLI: **session pooler**, port 5432.
3. The migration enables row-level security on every table with no policies, so the public anon key cannot read anything through Supabase's Data API. The app connects as the table owner and is not affected.

## First deployment

From your machine, with the session pooler URL as `DATABASE_URL` in `.env` (Python 3.10+):

```sh
pip install -r requirements.txt
alembic upgrade head
python -m backend.manage create-user <username> --role admin --full-name "<name>"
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

Uploads are limited by `MAX_UPLOAD_MB` (default 50, Supabase Free's per-file limit). Downloads of the original file also go through a 60-second signed URL.

## Local development

```sh
cp .env.example .env   # set JWT_SECRET
docker compose up --build
docker compose exec api python -m backend.manage create-user admin --role admin
```

Then log in and upload the workbook on Unggah Data.

Open http://localhost:8080 (override with `WEB_PORT`). The API container runs migrations on start. Without `DATABASE_URL` it uses the bundled Postgres; unless `USE_SUPABASE_STORAGE=true`, uploads are stored in a Docker volume. Reset everything with `docker compose down -v`.

For frontend work, `npm run dev` proxies `/api` to `localhost:8000`.

## Tests

```sh
pip install -r requirements-dev.txt
TEST_DATABASE_URL=postgresql://postgres:postgres@localhost:5432/aw_test pytest
```

`TEST_DATABASE_URL` must point to a throwaway database; the API tests drop and recreate its `public` schema.

## Schema changes

Edit `backend/models.py`, then `alembic revision --autogenerate -m "<change>"`, review the generated file in `migrations/versions/`, and run `alembic upgrade head`.
