import json
from datetime import date
from urllib.parse import quote

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import Response
from sqlalchemy.orm import Session

from .. import audit, exports, snapshots
from ..db import get_db
from ..models import User
from ..schemas import TableExport
from ..security import any_user

router = APIRouter(prefix="/api")
NO_STORE = {"Cache-Control": "private, no-store"}


def download(content: bytes, filename: str, media_type: str) -> Response:
    disposition = f"attachment; filename*=UTF-8''{quote(filename)}"
    return Response(content, media_type=media_type, headers={**NO_STORE, "Content-Disposition": disposition})


def _snapshot(db: Session, snapshot_date: date | None):
    snapshot = snapshots.by_date(db, snapshot_date) if snapshot_date else snapshots.latest(db)
    if snapshot is None:
        raise HTTPException(404, "Snapshot tidak ditemukan." if snapshot_date else "Belum ada data. Unggah workbook terlebih dahulu.")
    return snapshot


@router.get("/dashboard")
def dashboard(request: Request, date: date | None = None, db: Session = Depends(get_db), user: User = Depends(any_user)):
    snapshot = _snapshot(db, date)
    body = json.dumps(snapshots.payload(db, snapshot), ensure_ascii=False, separators=(",", ":"))
    audit.record(db, request, "dashboard.view", target_type="snapshot", target_id=snapshot.snapshot_date)
    db.commit()
    return Response(body, media_type="application/json", headers=NO_STORE)


@router.get("/snapshots/{snapshot_date}/export")
def export_snapshot(snapshot_date: date, request: Request, db: Session = Depends(get_db), user: User = Depends(any_user)):
    snapshot = _snapshot(db, snapshot_date)
    content = exports.snapshot_xlsx(snapshots.payload(db, snapshot))
    audit.record(db, request, "snapshot.export", target_type="snapshot", target_id=snapshot_date, details={"format": "xlsx"})
    db.commit()
    return download(content, f"asset-wellness-{snapshot_date}.xlsx", exports.XLSX)


@router.post("/exports/table")
def export_table(body: TableExport, request: Request, db: Session = Depends(get_db), user: User = Depends(any_user)):
    name = f"asset-wellness-{body.page}-{body.snapshot or 'data'}.{body.format}"
    if body.format == "csv":
        content, media_type = exports.table_csv(body.headers, body.rows), "text/csv; charset=utf-8"
    else:
        content, media_type = exports.table_xlsx(body.title or body.page, body.headers, body.rows), exports.XLSX
    audit.record(db, request, "table.export", target_type="table", target_id=f"{body.page}/{body.table}", details={
        "format": body.format, "rows": len(body.rows), "snapshot": body.snapshot, "filters": body.filters,
    })
    db.commit()
    return download(content, name, media_type)
