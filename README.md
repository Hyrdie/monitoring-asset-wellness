# Monitoring Asset Wellness — UBP Bukittinggi

Standalone Vercel project. React and Vite serve the interface. FastAPI reads a dated PostgreSQL snapshot. The application uses its own viewer credentials.

## Deploy

1. Extract the ZIP. Push the contents of this folder to a **private Git repository**. The seed contains real operational records.
2. Create a PostgreSQL database. Copy its pooled connection string with SSL enabled. Use a database user that can connect, create a table in the default schema, and read and insert rows.
3. In Vercel, import that repository. Select the root directory containing package.json and vercel.json. Use the Vite preset. The build command is npm run build and the output directory is dist. The api directory contains the Python function.
4. In the Vercel project settings, add the environment variables below for Production. For a preview deployment, set them for Preview as well, preferably with a separate database.
5. Deploy and open the HTTPS deployment URL. Sign in with the dashboard credentials you configured. On the first successful login, the backend creates the table and loads the bundled snapshot. Later reads use PostgreSQL. Vercel Deployment Protection is a separate platform setting that may also gate access to your URL.

| Variable | Value |
| --- | --- |
| DATABASE_URL | PostgreSQL connection string supplied by your provider |
| DASHBOARD_USER | Choose a viewer username using ASCII characters, without a colon |
| DASHBOARD_PASSWORD | Choose a strong unique ASCII password |

Keep these server variables unprefixed. Vite variables beginning with VITE_ can enter the public client bundle. To rotate access, update the credentials in Vercel and redeploy. This edition uses one shared read-only account. Signing out or reloading clears the loaded dashboard from the page.

## Included data and pages

The baseline is the dashboard snapshot dated 2 December 2026. The source workbook SHA-256 is ff1808fa601495969e396f1090d1acac7115d4b76f9163d8e3ff374928f9a31b. The private compressed seed contains the processed records used by the existing dashboard. The Vite output contains only interface assets.

The sidebar includes Ringkasan, Prioritas Tinjauan, Tren FO & Energi Losses, Analisis SR & WO, Kualitas Data, Detail Aset and Riwayat Wellness. Ringkasan uses column N from the unit sheets for ASSET-level records. Actual history uses Last Wellness from Maximo. The three-date comparison remains a separate demonstration under Riwayat Wellness.

Verify after deployment: the baseline summary shows 15 red, 46 yellow and 1,351 green (1,412 valid). The FO page shows 35 events before filtering. The history preview uses 1,414 assets by design.

## Supabase

Use the **transaction pooler** connection string (Project Settings → Database → Connection string → Transaction, port 6543) as `DATABASE_URL`, with `?sslmode=require`. The API already disables prepared statements, which the pooler requires. The default `postgres` role has the permissions the first-login seed needs.

## Local development with Docker

```sh
cp .env.example .env   # set DASHBOARD_USER and DASHBOARD_PASSWORD
docker compose up --build
```

Open http://localhost:8080 (override with `WEB_PORT`). Without `DATABASE_URL`, the API uses the bundled `db` Postgres container; set it in `.env` to run against Supabase. Reset local data with `docker compose down -v`.

Docker is for local runs only. Vercel builds from `package.json`, `vercel.json` and `api/` directly and ignores the Docker files.

## Maintenance

The SQL schema is in seed/schema.sql. Each database row holds a complete processed dashboard dataset for one date, including its history array. The API reads the most recent row. The initial seed runs only when the table is empty. Back up the database before changing its records. This export preserves the existing snapshot workflow. It does not include a workbook upload interface or automated Excel processing.

If login returns a database error, check the deployment's environment selection, connection string, database reachability and schema permissions. Redeploy after changing environment variables.
