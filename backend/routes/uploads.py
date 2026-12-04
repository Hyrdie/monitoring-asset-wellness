import hashlib
from datetime import date, datetime, timedelta, timezone

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile
from sqlalchemy import func, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from .. import audit, snapshots, storage, workbook
from ..config import settings
from ..db import get_db
from ..models import Snapshot, Upload, UploadStatus, User
from ..security import uploader
from .dashboard import download

router = APIRouter(prefix="/api/uploads")


def _out(upload: Upload, live_ids: set[int]) -> dict:
    return {
        "id": upload.id, "filename": upload.filename, "sizeBytes": upload.size_bytes, "sha256": upload.sha256,
        "snapshotDate": upload.snapshot_date.isoformat(), "status": upload.status.value, "error": upload.error,
        "summary": upload.summary, "createdAt": upload.created_at.isoformat(),
        "finishedAt": upload.finished_at.isoformat() if upload.finished_at else None,
        "uploadedBy": upload.user.username if upload.user else None,
        "live": upload.id in live_ids, "hasFile": bool(upload.storage_path),
    }


def _fail(db: Session, request: Request, upload: Upload, message: str) -> HTTPException:
    upload.status = UploadStatus.failed
    upload.error = message
    upload.finished_at = datetime.now(timezone.utc)
    audit.record(db, request, "upload.failed", target_type="upload", target_id=upload.id,
                 details={"filename": upload.filename, "snapshotDate": upload.snapshot_date.isoformat(), "error": message})
    db.commit()
    return HTTPException(422, message)


@router.post("", status_code=201)
def create_upload(request: Request, file: UploadFile = File(...), snapshot_date: date = Form(...),
                  db: Session = Depends(get_db), user: User = Depends(uploader)):
    if not (file.filename or "").lower().endswith(".xlsx"):
        raise HTTPException(400, "File harus berformat .xlsx.")
    if snapshot_date > date.today() + timedelta(days=1):  # server runs in UTC, users in WIB
        raise HTTPException(400, "Tanggal snapshot tidak boleh di masa depan.")
    content = file.file.read(settings.max_upload_bytes + 1)
    if len(content) > settings.max_upload_bytes:
        raise HTTPException(413, f"Ukuran file melebihi {settings.max_upload_bytes // (1024 * 1024)} MB.")

    upload = Upload(user_id=user.id, filename=file.filename[:255], content_type=file.content_type or "",
                    size_bytes=len(content), sha256=hashlib.sha256(content).hexdigest(), snapshot_date=snapshot_date,
                    status=UploadStatus.processing)
    db.add(upload)
    db.commit()

    path = f"{snapshot_date.year}/{upload.id}-{upload.sha256[:12]}.xlsx"
    try:
        storage.put(path, content, file.content_type)
        upload.storage_path = path
    except storage.StorageError as exc:
        raise _fail(db, request, upload, str(exc)) from exc
    try:
        dataset = workbook.parse(content, snapshot_date.isoformat())
    except Exception as exc:  # openpyxl raises many types for malformed files
        message = str(exc) if isinstance(exc, ValueError) else "Workbook tidak dapat dibaca."
        raise _fail(db, request, upload, message) from exc

    replaced = db.scalar(select(Snapshot.upload_id).where(Snapshot.snapshot_date == snapshot_date))
    try:
        snapshots.save(db, dataset, snapshot_date, upload.id)
    except SQLAlchemyError as exc:
        db.rollback()
        raise _fail(db, request, upload, "Data workbook gagal disimpan ke database.") from exc
    upload.status = UploadStatus.succeeded
    upload.summary = snapshots.counts(dataset)
    upload.finished_at = datetime.now(timezone.utc)
    audit.record(db, request, "upload.succeeded", target_type="upload", target_id=upload.id, details={
        "filename": upload.filename, "snapshotDate": snapshot_date.isoformat(), "counts": upload.summary,
        "replacedUploadId": replaced,
    })
    db.commit()
    return _out(upload, {upload.id})


@router.get("")
def list_uploads(request: Request, limit: int = 50, offset: int = 0, db: Session = Depends(get_db),
                 user: User = Depends(uploader)):
    limit = max(1, min(limit, 200))
    uploads = db.scalars(select(Upload).order_by(Upload.created_at.desc(), Upload.id.desc()).limit(limit).offset(offset)).all()
    live_ids = set(db.scalars(select(Snapshot.upload_id).where(Snapshot.upload_id.is_not(None))))
    total = db.scalar(select(func.count(Upload.id)))
    audit.record(db, request, "upload.list")
    db.commit()
    return {"items": [_out(u, live_ids) for u in uploads], "total": total}


@router.get("/{upload_id}/file")
def download_upload(upload_id: int, request: Request, db: Session = Depends(get_db), user: User = Depends(uploader)):
    upload = db.get(Upload, upload_id)
    if upload is None or not upload.storage_path:
        raise HTTPException(404, "File unggahan tidak ditemukan.")
    try:
        content = storage.get(upload.storage_path)
    except storage.StorageError as exc:
        raise HTTPException(502, str(exc)) from exc
    audit.record(db, request, "upload.download", target_type="upload", target_id=upload.id,
                 details={"filename": upload.filename})
    db.commit()
    return download(content, upload.filename, upload.content_type or "application/octet-stream")
