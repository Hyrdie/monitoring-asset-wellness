import io

import pytest
from fastapi.testclient import TestClient
from openpyxl import load_workbook
from sqlalchemy import select, text

from .conftest import TEST_DB, build_workbook, maximo_export, to_xls

pytestmark = pytest.mark.skipif(not TEST_DB, reason="set TEST_DATABASE_URL to an empty PostgreSQL database")


@pytest.fixture(scope="module")
def app():
    from alembic import command
    from alembic.config import Config

    from backend.db import engine
    with engine.begin() as conn:
        conn.execute(text("DROP SCHEMA public CASCADE; CREATE SCHEMA public"))
    command.upgrade(Config("alembic.ini"), "head")

    from backend.db import SessionLocal
    from backend.main import app
    from backend.models import Role, User
    from backend.security import hash_password
    with SessionLocal() as db:
        for name, role in [("admin", Role.admin), ("upl", Role.uploader), ("view", Role.viewer)]:
            db.add(User(username=name, full_name=name.title(), role=role, password_hash=hash_password("password-123")))
        db.commit()
    return app


def login(app, username, password="password-123"):
    client = TestClient(app)
    response = client.post("/api/auth/login", json={"username": username, "password": password})
    assert response.status_code == 200, response.text
    return client


def actions(username=None):
    from backend.db import SessionLocal
    from backend.models import AuditLog
    with SessionLocal() as db:
        query = select(AuditLog.action).order_by(AuditLog.id)
        if username:
            query = query.where(AuditLog.username == username)
        return db.scalars(query).all()


def start(client, content, day="2026-12-02", name="Database for Dashboard Asset Wellness.xlsx"):
    return client.post("/api/uploads", json={"filename": name, "sizeBytes": len(content),
                                             "contentType": "application/octet-stream", "snapshotDate": day})


def upload(client, content=None, day="2026-12-02", name="Database for Dashboard Asset Wellness.xlsx"):
    """Start, send the file to the returned URL (the API itself without Supabase), then complete."""
    content = content or build_workbook()
    started = start(client, content, day, name)
    if started.status_code != 201:
        return started
    sent = client.put(started.json()["uploadUrl"], content=content)
    assert sent.status_code == 204, sent.text
    return client.post(f"/api/uploads/{started.json()['upload']['id']}/complete")


def original(client, upload_id):
    url = client.get(f"/api/uploads/{upload_id}/file").json()["url"]
    return client.get(url).content


def test_login_failures_are_audited(app):
    client = TestClient(app)
    assert client.post("/api/auth/login", json={"username": "admin", "password": "wrong-pass"}).status_code == 401
    assert client.post("/api/auth/login", json={"username": "ghost", "password": "wrong-pass"}).status_code == 401
    assert client.get("/api/auth/me").status_code == 401
    assert actions("ghost") == ["auth.login_failed"]
    assert "auth.login_failed" in actions("admin")


def test_roles(app):
    viewer, uploader, admin = login(app, "view"), login(app, "upl"), login(app, "admin")
    assert viewer.get("/api/auth/me").json()["role"] == "viewer"
    assert upload(viewer).status_code == 403
    assert viewer.get("/api/uploads").status_code == 403
    assert viewer.get("/api/users").status_code == 403
    assert viewer.get("/api/audit-logs").status_code == 403
    assert uploader.get("/api/users").status_code == 403
    assert uploader.get("/api/audit-logs").status_code == 403
    assert uploader.get("/api/uploads").status_code == 200
    assert admin.get("/api/users").status_code == 200
    assert admin.get("/api/audit-logs").status_code == 200


def test_upload_goes_live_and_is_recorded(app):
    uploader, viewer = login(app, "upl"), login(app, "view")
    assert viewer.get("/api/dashboard").status_code == 404

    response = upload(uploader)
    assert response.status_code == 200, response.text
    assert response.json()["summary"] == {"maximo": 5, "unitRows": 3, "fo": 0, "sr": 0, "wo": 3, "issues": 3}

    data = viewer.get("/api/dashboard").json()
    assert data["snapshot"] == "2026-12-02" and len(data["unitRows"]) == 3
    assert data["history"][0]["states"]["BS01AAA10GH001-001"] == "MERAH"

    # Re-uploading the same date replaces the snapshot; a later date becomes the live one.
    assert upload(uploader).status_code == 200
    assert upload(uploader, day="2026-12-03").status_code == 200
    data = viewer.get("/api/dashboard").json()
    assert data["snapshot"] == "2026-12-03" and [h["date"] for h in data["history"]] == ["2026-12-02", "2026-12-03"]

    history = uploader.get("/api/uploads").json()
    assert history["total"] == 3
    assert [u["live"] for u in history["items"]] == [True, True, False] and history["maxUploadMb"] == 50
    assert original(uploader, history["items"][0]["id"])[:2] == b"PK"
    assert {"upload.succeeded", "upload.list", "upload.download"} <= set(actions("upl"))


def test_bad_upload_is_recorded_as_failed(app):
    uploader = login(app, "upl")
    response = upload(uploader, content=b"not a workbook")
    assert response.status_code == 422
    latest = uploader.get("/api/uploads").json()["items"][0]
    assert latest["status"] == "failed" and latest["error"]
    assert "upload.failed" in actions("upl")
    assert start(uploader, b"x", name="data.csv").status_code == 400
    stale = uploader.post("/api/uploads", data={"snapshot_date": "2026-12-02"}, files={"file": ("a.xlsx", b"PK", "x")})
    assert stale.status_code == 400 and "Muat ulang" in stale.json()["detail"]
    invalid = uploader.post("/api/uploads", json={"filename": "a.xlsx", "sizeBytes": 0, "snapshotDate": "2026-12-02"})
    assert invalid.status_code == 422 and "input" not in invalid.json()["detail"][0]
    assert start(uploader, b"x" * (50 * 1024 * 1024 + 1)).status_code == 413


def test_upload_steps_are_guarded(app):
    uploader, admin = login(app, "upl"), login(app, "admin")
    started = start(uploader, b"x").json()
    upload_id = started["upload"]["id"]
    assert started["upload"]["status"] == "processing" and started["uploadUrl"] == f"/api/uploads/{upload_id}/content"
    assert uploader.get(f"/api/uploads/{upload_id}/file").status_code == 404  # no file until it is processed
    # Completing before the file arrives fails the upload instead of leaving it processing.
    assert uploader.post(f"/api/uploads/{upload_id}/complete").status_code == 422
    assert uploader.post(f"/api/uploads/{upload_id}/complete").status_code == 409

    other = start(admin, b"x").json()["upload"]["id"]
    assert uploader.put(f"/api/uploads/{other}/content", content=b"x").status_code == 404  # someone else's upload
    aborted = admin.post(f"/api/uploads/{other}/abort", json={"error": "Koneksi terputus"})
    assert aborted.json()["status"] == "failed" and aborted.json()["error"] == "Koneksi terputus"


def test_stuck_upload_is_marked_failed(app):
    from backend.db import SessionLocal
    uploader = login(app, "upl")
    upload_id = start(uploader, b"x").json()["upload"]["id"]
    with SessionLocal() as db:
        db.execute(text("UPDATE uploads SET created_at = now() - interval '11 minutes' WHERE id = :id"), {"id": upload_id})
        db.commit()
    stuck = next(u for u in uploader.get("/api/uploads").json()["items"] if u["id"] == upload_id)
    assert stuck["status"] == "failed" and "batas waktu" in stuck["error"]


def test_xls_upload(app):
    uploader = login(app, "upl")
    response = upload(uploader, content=to_xls(build_workbook()), name="Database for Dashboard Asset Wellness.xls")
    assert response.status_code == 200, response.text
    assert response.json()["summary"] == {"maximo": 5, "unitRows": 3, "fo": 0, "sr": 0, "wo": 3, "issues": 3}
    assert original(uploader, response.json()["id"]).startswith(b"\xd0\xcf\x11\xe0")


def test_maximo_export_updates_wellness(app):
    uploader, viewer = login(app, "upl"), login(app, "view")
    assert upload(uploader, day="2026-12-02").status_code == 200
    export = maximo_export({"BS01AAA10GH002-001": {"Last Wellness": "MERAH", "Tanggal Judgement": "12/10/26"}})
    response = upload(uploader, content=export, day="2026-12-10", name="01076167.xls")
    assert response.status_code == 200, response.text
    summary = response.json()["summary"]
    assert (summary["source"], summary["baseSnapshotDate"], summary["unitRows"], summary["wo"]) == ("assets", "2026-12-03", 3, 3)

    data = viewer.get("/api/dashboard").json()
    assert data["snapshot"] == "2026-12-10"
    valve = next(r for r in data["unitRows"] if r["kks"] == "BS01AAA10GH002-001")
    assert valve["summaryWell"] == "MERAH" and valve["sheetAcr"] == 10.0
    assert data["history"][-2]["states"]["BS01AAA10GH002-001"] == "KUNING"  # earlier snapshot unchanged

    too_early = upload(uploader, content=export, day="2020-01-01", name="01076167.xls")
    assert too_early.status_code == 422 and "Belum ada snapshot" in too_early.json()["detail"]


def test_exports(app):
    viewer = login(app, "view")
    upload(login(app, "upl"))
    body = {"page": "fo", "table": "fo-rows", "title": "FO", "snapshot": "2026-12-02", "filters": "Semua data",
            "headers": ["KKS", "Catatan"], "rows": [["BS01", "=HYPERLINK(\"x\")"]]}
    csv = viewer.post("/api/exports/table", json={**body, "format": "csv"})
    assert csv.status_code == 200
    assert csv.content.decode("utf-8-sig").splitlines()[1] == '"BS01";"\'=HYPERLINK(""x"")"'
    xlsx = viewer.post("/api/exports/table", json={**body, "format": "xlsx"})
    cell = load_workbook(io.BytesIO(xlsx.content)).active["B2"]
    assert cell.value == '=HYPERLINK("x")' and cell.data_type == "s"
    full = viewer.get("/api/snapshots/2026-12-02/export")
    assert full.status_code == 200
    book = load_workbook(io.BytesIO(full.content))
    assert book.sheetnames == ["Info", "Aset", "Unit", "Prioritas", "WO", "Usia Judgement", "Kualitas Data"]
    priority = list(book["Prioritas"].values)
    assert priority[0][:2] == ("Kategori", "Keterangan Kategori") and "Jumlah WO" in priority[0]
    assert priority[1][2] == "BS01AAA10GH001-001" and priority[1][priority[0].index("Jumlah WO")] == 3
    assert book["Kualitas Data"]["A1"].value == "Temuan"
    assert actions("view").count("table.export") == 2 and "snapshot.export" in actions("view")

    from pptx import Presentation
    report = viewer.post("/api/exports/wellness-report", json={
        "format": "pptx", "title": "Hasil Asset Wellness", "periods": ["2 Des 2026"],
        "rows": [{"label": "Singkarak · Unit 1", "counts": [[1, 1, 0]]}]})
    assert report.status_code == 200, report.text
    titles = [slide.shapes[0].text_frame.paragraphs[0].text for slide in Presentation(io.BytesIO(report.content)).slides]
    assert titles == ["RINGKASAN ASSET WELLNESS SAAT INI", "PERBANDINGAN ASSET WELLNESS"]
    excel = viewer.post("/api/exports/wellness-report", json={
        "format": "xlsx", "periods": ["2 Des 2026", "9 Des 2026"],
        "rows": [{"label": "Singkarak · Unit 1", "counts": [[1, 1, 0], [0, 2, 0]]}],
        "assets": [{"plant": "Singkarak", "kks": "BS01AAA10GH001-001", "wellness": "KUNING", "judgement": "5 Des 2026"},
                   {"plant": "Singkarak", "kks": "BS01AAA10GH002-001", "wellness": "KUNING"}]})
    assert excel.status_code == 200, excel.text
    sheet = load_workbook(io.BytesIO(excel.content))["Singkarak"]
    assert [sheet[f"M{r}"].value for r in (2, 4, 5)] == ["Engineering Judgement", "5 Des 2026", None]


def test_user_management(app):
    admin = login(app, "admin")
    created = admin.post("/api/users", json={"username": "New.User", "fullName": "N", "role": "viewer",
                                             "password": "password-123"})
    assert created.status_code == 201 and created.json()["username"] == "new.user"
    assert admin.post("/api/users", json={"username": "new.user", "role": "viewer", "password": "password-123"}).status_code == 409
    assert admin.post("/api/users", json={"username": "x", "role": "viewer", "password": "short"}).status_code == 422

    user_id = created.json()["id"]
    session = login(app, "new.user")
    assert admin.patch(f"/api/users/{user_id}", json={"role": "uploader"}).status_code == 200
    assert session.get("/api/auth/me").status_code == 401  # role change revokes existing sessions
    session = login(app, "new.user")
    assert session.get("/api/uploads").status_code == 200
    assert admin.patch(f"/api/users/{user_id}", json={"isActive": False}).status_code == 200
    assert session.get("/api/auth/me").status_code == 401
    assert TestClient(app).post("/api/auth/login", json={"username": "new.user", "password": "password-123"}).status_code == 401

    me = admin.get("/api/auth/me").json()
    assert admin.patch(f"/api/users/{me['id']}", json={"role": "viewer"}).status_code == 400
    assert admin.patch(f"/api/users/{me['id']}", json={"password": "another-pass-1"}).status_code == 200
    assert admin.get("/api/auth/me").status_code == 200  # own session is reissued

    logs = admin.get("/api/audit-logs", params={"action": "user.update"}).json()
    assert logs["total"] == 3
    assert logs["items"][0]["details"]["changes"] == {"password": "reset"}
    assert admin.post("/api/auth/logout").status_code == 204
    assert admin.get("/api/auth/me").status_code == 401
    assert "auth.logout" in actions("admin")


def test_age_confirmations(app):
    uploader, viewer = login(app, "upl"), login(app, "view")
    body = {"kks": "bs01aaa10gh001-001", "category": "m", "confirmed": "ST", "note": "Umur operasi 29 tahun"}
    assert viewer.post("/api/age-confirmations", json=body).status_code == 403
    assert uploader.post("/api/age-confirmations", json={**body, "confirmed": "X"}).status_code == 422
    created = uploader.post("/api/age-confirmations", json=body)
    assert created.status_code == 201, created.text
    assert created.json()["kks"] == "BS01AAA10GH001-001"
    assert (created.json()["category"], created.json()["confirmed"], created.json()["decision"]) == ("M", "ST", "tidak_sesuai")
    same = uploader.post("/api/age-confirmations", json={**body, "confirmed": "M"}).json()
    assert same["decision"] == "sesuai"
    history = viewer.get("/api/age-confirmations").json()
    assert [(h["username"], h["confirmed"]) for h in history] == [("upl", "M"), ("upl", "ST")]
    unit = list(load_workbook(io.BytesIO(viewer.get("/api/snapshots/2026-12-02/export").content))["Unit"].values)
    category = {row[0]: row[unit[0].index("Kategori Umur")] for row in unit[1:]}
    assert category["BS01AAA10GH001-001"] == "Muda (dikonfirmasi)" and category["BS01AAA10GH002-001"] == "Tua"
