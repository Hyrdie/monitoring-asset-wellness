import dataclasses

import httpx
import pytest

from backend import storage


@pytest.fixture
def supabase(monkeypatch):
    configured = dataclasses.replace(storage.settings, use_supabase_storage=True, supabase_url="https://ref.supabase.co",
                                     supabase_secret_key="sb_secret_k", supabase_storage_bucket="uploads")
    monkeypatch.setattr(storage, "settings", configured)
    calls = []

    def respond(body, status=200):
        def post(url, **kwargs):
            calls.append((url, kwargs))
            return httpx.Response(status, json=body)
        monkeypatch.setattr(storage.httpx, "post", post)
    return respond, calls


def test_signed_upload_url(supabase):
    respond, calls = supabase
    respond({"url": "/object/upload/sign/uploads/2026/1-ab.xlsx?token=t"})
    assert storage.signed_upload_url("2026/1-ab.xlsx") == "https://ref.supabase.co/storage/v1/object/upload/sign/uploads/2026/1-ab.xlsx?token=t"
    url, kwargs = calls[0]
    assert url == "https://ref.supabase.co/storage/v1/object/upload/sign/uploads/2026/1-ab.xlsx"
    assert kwargs["headers"]["apikey"] == "sb_secret_k"


def test_signed_download_url_keeps_the_original_name(supabase):
    respond, calls = supabase
    respond({"signedURL": "/object/sign/uploads/2026/1-ab.xls?token=t"})
    url = storage.signed_download_url("2026/1-ab.xls", "Database Asset Wellness.xls")
    assert url == "https://ref.supabase.co/storage/v1/object/sign/uploads/2026/1-ab.xls?token=t&download=Database%20Asset%20Wellness.xls"
    assert calls[0][1]["json"] == {"expiresIn": 60}


def test_signing_errors_are_reported(supabase):
    respond, _ = supabase
    respond({"error": "Bucket not found"}, status=400)
    with pytest.raises(storage.StorageError, match="Bucket not found"):
        storage.signed_upload_url("2026/1-ab.xlsx")


def test_local_storage_has_no_signed_urls():
    assert storage.signed_upload_url("a.xlsx") is None and storage.signed_download_url("a.xlsx", "a.xlsx") is None
