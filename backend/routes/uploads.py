import hashlib
import logging
import secrets
import time
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import func, select, update
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from .. import audit, snapshots, storage, workbook
from ..config import settings
from ..db import get_db
from ..models import Role, Snapshot, Upload, UploadStatus, User
from ..schemas import UploadAbort, UploadStart
from ..security import uploader
from .dashboard import download

router = APIRouter(prefix="/api/uploads")
log = logging.getLogger(__name__)
# A serverless function killed at its time limit cannot mark its upload as failed.
STALE_AFTER = timedelta(minutes=10)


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


def _max_mb() -> int:
    return settings.max_upload_bytes // (1024 * 1024)


def _pending(db: Session, upload_id: int, user: User) -> Upload:
    """An upload still waiting for its file, owned by this user (or any, for an admin)."""
    upload = db.get(Upload, upload_id)
    if upload is None or (upload.user_id != user.id and user.role != Role.admin):
        raise HTTPException(404, "Unggahan tidak ditemukan.")
    if upload.status != UploadStatus.processing:
        raise HTTPException(409, "Unggahan ini sudah selesai diproses.")
    return upload


@router.post("", status_code=201)
def start_upload(body: UploadStart, request: Request, db: Session = Depends(get_db), user: User = Depends(uploader)):
    """Step 1: register the upload and return where the browser should send the file."""
    extension = Path(body.filename).suffix.lower()
    if extension not in (".xlsx", ".xls"):
        raise HTTPException(400, "File harus berformat .xlsx atau .xls.")
    if body.snapshot_date > date.today() + timedelta(days=1):  # server runs in UTC, users in WIB
        raise HTTPException(400, "Tanggal snapshot tidak boleh di masa depan.")
    if body.size_bytes > settings.max_upload_bytes:
        raise HTTPException(413, f"Ukuran file melebihi {_max_mb()} MB.")

    upload = Upload(user_id=user.id, filename=body.filename[:255], content_type=body.content_type[:255],
                    size_bytes=body.size_bytes, sha256="", snapshot_date=body.snapshot_date,
                    status=UploadStatus.processing)
    db.add(upload)
    db.flush()
    upload.storage_path = f"{body.snapshot_date.year}/{upload.id}-{secrets.token_hex(6)}{extension}"
    try:
        url = storage.signed_upload_url(upload.storage_path)
    except storage.StorageError as exc:
        raise _fail(db, request, upload, str(exc)) from exc
    db.commit()
    return {"upload": _out(upload, set()), "uploadUrl": url or f"/api/uploads/{upload.id}/content"}


@router.put("/{upload_id}/content", status_code=204)
async def put_local_content(upload_id: int, request: Request, db: Session = Depends(get_db), user: User = Depends(uploader)):
    """Step 2 without Supabase: the browser sends the file to the API, which keeps it in LOCAL_STORAGE_DIR."""
    if settings.use_supabase_storage:
        raise HTTPException(404)
    upload = _pending(db, upload_id, user)
    content = bytearray()
    async for chunk in request.stream():
        content += chunk
        if len(content) > settings.max_upload_bytes:
            raise HTTPException(413, f"Ukuran file melebihi {_max_mb()} MB.")
    try:
        storage.put(upload.storage_path, bytes(content), upload.content_type)
    except storage.StorageError as exc:
        raise HTTPException(502, str(exc)) from exc


@router.post("/{upload_id}/abort")
def abort_upload(upload_id: int, body: UploadAbort, request: Request, db: Session = Depends(get_db),
                 user: User = Depends(uploader)):
    """The browser could not send the file."""
    upload = _pending(db, upload_id, user)
    _fail(db, request, upload, body.error or "File gagal dikirim ke penyimpanan.")
    return _out(upload, set())


@router.post("/{upload_id}/complete")
def complete_upload(upload_id: int, request: Request, db: Session = Depends(get_db), user: User = Depends(uploader)):
    """Step 3: read the stored file, parse it and publish the snapshot."""
    upload = _pending(db, upload_id, user)
    started = time.monotonic()
    step = lambda name: log.warning("upload %s: %s after %.1fs", upload_id, name, time.monotonic() - started)
    try:
        content = storage.get(upload.storage_path)
    except storage.StorageError as exc:
        raise _fail(db, request, upload, str(exc)) from exc
    step(f"downloaded {len(content)} bytes")
    upload.size_bytes = len(content)
    upload.sha256 = hashlib.sha256(content).hexdigest()
    if len(content) > settings.max_upload_bytes:
        raise _fail(db, request, upload, f"Ukuran file melebihi {_max_mb()} MB.")
    snapshot_date = upload.snapshot_date
    try:
        kind, parsed = workbook.read(content, snapshot_date.isoformat())
    except Exception as exc:  # openpyxl and xlrd raise many types for malformed files
        message = str(exc) if isinstance(exc, ValueError) else "Workbook tidak dapat dibaca."
        raise _fail(db, request, upload, message) from exc
    extra = {}
    if kind == "full":
        dataset = parsed
    else:
        # A List of Assets on its own updates the MAXIMO data of the latest snapshot up to this date.
        base = db.scalar(select(Snapshot).where(Snapshot.snapshot_date <= snapshot_date)
                         .order_by(Snapshot.snapshot_date.desc()).limit(1))
        if base is None:
            raise _fail(db, request, upload, "Belum ada snapshot pada atau sebelum tanggal ini. Unggah workbook "
                                             "Database for Dashboard Asset Wellness lengkap terlebih dahulu.")
        dataset = workbook.with_assets({
            **snapshots.datasets(db, base), "snapshot": snapshot_date.isoformat(), "cutoff": base.acr_cutoff,
            "size": base.acr_size, "topCount": base.top_count, "observedMonths": base.observed_months,
        }, parsed)
        extra = {"source": "assets", "baseSnapshotDate": base.snapshot_date.isoformat()}
    step(f"parsed {kind} {snapshots.counts(dataset)}")

    replaced = db.scalar(select(Snapshot.upload_id).where(Snapshot.snapshot_date == snapshot_date))
    try:
        snapshots.save(db, dataset, snapshot_date, upload.id)
    except SQLAlchemyError as exc:
        db.rollback()
        raise _fail(db, request, upload, "Data workbook gagal disimpan ke database.") from exc
    step("saved snapshot")
    upload.status = UploadStatus.succeeded
    upload.summary = {**snapshots.counts(dataset), **extra}
    upload.finished_at = datetime.now(timezone.utc)
    audit.record(db, request, "upload.succeeded", target_type="upload", target_id=upload.id, details={
        "filename": upload.filename, "snapshotDate": snapshot_date.isoformat(), "counts": upload.summary,
        "replacedUploadId": replaced,
    })
    db.commit()
    step("committed")
    return _out(upload, {upload.id})


@router.get("")
def list_uploads(request: Request, limit: int = 50, offset: int = 0, db: Session = Depends(get_db),
                 user: User = Depends(uploader)):
    limit = max(1, min(limit, 200))
    db.execute(update(Upload).where(Upload.status == UploadStatus.processing,
                                    Upload.created_at < datetime.now(timezone.utc) - STALE_AFTER)
               .values(status=UploadStatus.failed, finished_at=func.now(),
                       error="Proses terhenti karena melebihi batas waktu server. Silakan unggah ulang."))
    uploads = db.scalars(select(Upload).order_by(Upload.created_at.desc(), Upload.id.desc()).limit(limit).offset(offset)).all()
    live_ids = set(db.scalars(select(Snapshot.upload_id).where(Snapshot.upload_id.is_not(None))))
    total = db.scalar(select(func.count(Upload.id)))
    audit.record(db, request, "upload.list")
    db.commit()
    return {"items": [_out(u, live_ids) for u in uploads], "total": total, "maxUploadMb": _max_mb()}


def _stored(db: Session, upload_id: int) -> Upload:
    upload = db.get(Upload, upload_id)
    if upload is None or not upload.storage_path or upload.status == UploadStatus.processing:
        raise HTTPException(404, "File unggahan tidak ditemukan.")
    return upload


@router.get("/{upload_id}/file")
def download_upload(upload_id: int, request: Request, db: Session = Depends(get_db), user: User = Depends(uploader)):
    """Where to download the original file: a short-lived Supabase URL, or the API itself for local storage."""
    upload = _stored(db, upload_id)
    try:
        url = storage.signed_download_url(upload.storage_path, upload.filename)
    except storage.StorageError as exc:
        raise HTTPException(502, str(exc)) from exc
    audit.record(db, request, "upload.download", target_type="upload", target_id=upload.id,
                 details={"filename": upload.filename})
    db.commit()
    return {"url": url or f"/api/uploads/{upload.id}/content"}


@router.get("/{upload_id}/content")
def get_local_content(upload_id: int, db: Session = Depends(get_db), user: User = Depends(uploader)):
    if settings.use_supabase_storage:
        raise HTTPException(404)
    upload = _stored(db, upload_id)
    try:
        content = storage.get(upload.storage_path)
    except storage.StorageError as exc:
        raise HTTPException(404, str(exc)) from exc
    return download(content, upload.filename, upload.content_type or "application/octet-stream")
