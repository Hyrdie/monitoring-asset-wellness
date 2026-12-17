"""Uploaded file storage: Supabase Storage when USE_SUPABASE_STORAGE is on, otherwise a local directory.
With Supabase the browser sends and fetches files directly through signed URLs, bypassing Vercel's 4.5 MB body limit."""
from pathlib import Path
from urllib.parse import quote

import httpx

from .config import settings


class StorageError(Exception):
    pass


def _storage_config() -> tuple[str, str, str]:
    if not settings.supabase_url or not settings.supabase_secret_key:
        raise StorageError("Supabase Storage belum dikonfigurasi (SUPABASE_URL dan SUPABASE_SECRET_KEY).")
    base_url = settings.supabase_url.rstrip("/")
    if base_url.endswith("/rest/v1"):
        raise StorageError("SUPABASE_URL tidak boleh diakhiri /rest/v1.")
    return base_url, settings.supabase_secret_key, settings.supabase_storage_bucket


def _object_url(base_url: str, bucket: str, path: str, *, authenticated: bool) -> str:
    access = "authenticated/" if authenticated else ""
    return f"{base_url}/storage/v1/object/{access}{quote(bucket, safe='')}/{quote(path, safe='/')}"


def _headers(secret_key: str) -> dict[str, str]:
    return {"apikey": secret_key, "Authorization": f"Bearer {secret_key}"}


def _storage_error(action: str, response: httpx.Response) -> StorageError:
    detail = response.text[:300] or response.reason_phrase
    return StorageError(f"Gagal {action} file di Supabase Storage: {detail}")


def _local_path(path: str) -> Path:
    root = Path(settings.local_storage_dir).resolve()
    target = (root / path).resolve()
    if root not in target.parents:
        raise StorageError("Path penyimpanan tidak valid.")
    return target


def put(path: str, content: bytes, content_type: str):
    if not settings.use_supabase_storage:
        target = _local_path(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(content)
        return
    base_url, secret_key, bucket = _storage_config()
    headers = {
        **_headers(secret_key),
        "Content-Type": content_type or "application/octet-stream",
        "cache-control": "no-cache",
        "x-upsert": "true",
    }
    try:
        response = httpx.post(_object_url(base_url, bucket, path, authenticated=False),
                              headers=headers, content=content, timeout=30)
    except httpx.HTTPError as exc:
        raise StorageError("Tidak dapat terhubung ke Supabase Storage.") from exc
    if response.status_code not in {200, 201}:
        raise _storage_error("menyimpan", response)


def get(path: str) -> bytes:
    if not settings.use_supabase_storage:
        try:
            return _local_path(path).read_bytes()
        except FileNotFoundError as exc:
            raise StorageError("File tidak ditemukan.") from exc
    base_url, secret_key, bucket = _storage_config()
    try:
        response = httpx.get(_object_url(base_url, bucket, path, authenticated=True),
                             headers=_headers(secret_key), timeout=30)
    except httpx.HTTPError as exc:
        raise StorageError("Tidak dapat terhubung ke Supabase Storage.") from exc
    if response.status_code == 404:
        raise StorageError("File tidak ditemukan.")
    if response.status_code != 200:
        raise _storage_error("mengambil", response)
    return response.content


def _signed(action: str, endpoint: str, path: str, body: dict, key: str) -> str:
    base_url, secret_key, bucket = _storage_config()
    try:
        response = httpx.post(f"{base_url}/storage/v1/object/{endpoint}/{quote(bucket, safe='')}/{quote(path, safe='/')}",
                              headers=_headers(secret_key), json=body, timeout=30)
    except httpx.HTTPError as exc:
        raise StorageError("Tidak dapat terhubung ke Supabase Storage.") from exc
    if response.status_code != 200:
        raise _storage_error(action, response)
    return f"{base_url}/storage/v1{response.json()[key]}"


def signed_upload_url(path: str) -> str | None:
    """URL the browser can PUT the file to (valid for 2 hours), or None for local storage."""
    if not settings.use_supabase_storage:
        return None
    return _signed("menyiapkan unggahan", "upload/sign", path, {}, "url")


def signed_download_url(path: str, filename: str, expires_in: int = 60) -> str | None:
    """Short-lived URL that downloads the file under its original name, or None for local storage."""
    if not settings.use_supabase_storage:
        return None
    url = _signed("menyiapkan unduhan", "sign", path, {"expiresIn": expires_in}, "signedURL")
    return f"{url}&download={quote(filename)}"
