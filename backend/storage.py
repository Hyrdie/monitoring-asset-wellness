"""Uploaded file storage: Supabase Storage when configured, otherwise a local directory."""
from pathlib import Path
from urllib.parse import quote

import httpx

from .config import settings


class StorageError(Exception):
    pass


def _supabase_url(path: str) -> str:
    return f"{settings.supabase_url}/storage/v1/object/{settings.storage_bucket}/{quote(path)}"


def _headers() -> dict:
    return {"Authorization": f"Bearer {settings.supabase_service_key}", "apikey": settings.supabase_service_key}


def _local_path(path: str) -> Path:
    root = Path(settings.local_storage_dir).resolve()
    target = (root / path).resolve()
    if root not in target.parents:
        raise StorageError("Path penyimpanan tidak valid.")
    return target


def _backend() -> str:
    if settings.supabase_url and settings.supabase_service_key:
        return "supabase"
    if settings.local_storage_dir:
        return "local"
    raise StorageError("Penyimpanan file belum dikonfigurasi (SUPABASE_URL atau LOCAL_STORAGE_DIR).")


def put(path: str, content: bytes, content_type: str):
    if _backend() == "local":
        target = _local_path(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(content)
        return
    response = httpx.post(_supabase_url(path), content=content, timeout=30,
                          headers={**_headers(), "Content-Type": content_type or "application/octet-stream"})
    if response.status_code >= 300:
        raise StorageError(f"Gagal menyimpan file ke Supabase Storage ({response.status_code}).")


def get(path: str) -> bytes:
    if _backend() == "local":
        try:
            return _local_path(path).read_bytes()
        except FileNotFoundError as exc:
            raise StorageError("File tidak ditemukan.") from exc
    response = httpx.get(_supabase_url(path), headers=_headers(), timeout=30)
    if response.status_code >= 300:
        raise StorageError(f"Gagal mengambil file dari Supabase Storage ({response.status_code}).")
    return response.content
