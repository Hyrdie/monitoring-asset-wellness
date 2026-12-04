"""Read-only dashboard API. The first authorized read initializes an empty database."""
import gzip
import hmac
import json
import os
from pathlib import Path

import psycopg
from fastapi import Depends, FastAPI, HTTPException
from fastapi.responses import Response
from fastapi.security import HTTPBasic, HTTPBasicCredentials
from psycopg.types.json import Jsonb

app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
basic = HTTPBasic(auto_error=False)
seed_dir = Path(__file__).resolve().parents[1] / "seed"


def require_access(credentials: HTTPBasicCredentials | None = Depends(basic)):
    user = os.getenv("DASHBOARD_USER")
    password = os.getenv("DASHBOARD_PASSWORD")
    if not user or not password:
        raise HTTPException(503, "Akun dashboard belum dikonfigurasi.")
    if credentials is None:
        raise HTTPException(401, "Silakan masuk.")
    user_ok = hmac.compare_digest(credentials.username.encode(), user.encode())
    password_ok = hmac.compare_digest(credentials.password.encode(), password.encode())
    if not (user_ok and password_ok):
        raise HTTPException(401, "Nama pengguna atau kata sandi salah.")


def latest(conn):
    return conn.execute(
        "SELECT payload::text FROM aw_dashboard_snapshot ORDER BY snapshot_date DESC LIMIT 1"
    ).fetchone()


@app.get("/api/dashboard", dependencies=[Depends(require_access)])
def dashboard():
    url = os.getenv("DATABASE_URL")
    if not url:
        raise HTTPException(503, "DATABASE_URL belum dikonfigurasi.")
    try:
        with psycopg.connect(url, connect_timeout=10, prepare_threshold=None) as conn:
            # Serialize first-time DDL and seed import across concurrent cold starts.
            if not conn.execute("SELECT to_regclass('aw_dashboard_snapshot')").fetchone()[0]:
                conn.execute("SELECT pg_advisory_xact_lock(724013510)")
                conn.execute((seed_dir / "schema.sql").read_text())
            row = latest(conn)
            if row is None:
                with gzip.open(seed_dir / "2026-12-02.json.gz", "rt", encoding="utf8") as f:
                    dataset = json.load(f)
                conn.execute(
                    "INSERT INTO aw_dashboard_snapshot VALUES (%s, %s) ON CONFLICT DO NOTHING",
                    (dataset["snapshot"], Jsonb(dataset)),
                )
                row = latest(conn)
        return Response(row[0], media_type="application/json", headers={"Cache-Control": "private, no-store"})
    except (psycopg.Error, OSError, ValueError) as exc:
        raise HTTPException(503, "Gagal membaca database dashboard. Periksa koneksi dan izin PostgreSQL.") from exc
