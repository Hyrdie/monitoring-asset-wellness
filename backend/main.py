from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy.exc import OperationalError

from .routes import age_confirmations, audit_logs, auth, dashboard, uploads, users

app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
app.add_middleware(GZipMiddleware, minimum_size=1024)
for module in (auth, users, dashboard, uploads, audit_logs, age_confirmations):
    app.include_router(module.router)


@app.exception_handler(OperationalError)
def database_unavailable(request: Request, exc: OperationalError):
    return JSONResponse({"detail": "Database tidak dapat dihubungi. Periksa DATABASE_URL."}, status_code=503)


STALE_PAGE = "Halaman ini versi lama. Muat ulang halaman (Ctrl+Shift+R atau Cmd+Shift+R), lalu coba lagi."


@app.exception_handler(RequestValidationError)
def invalid_request(request: Request, exc: RequestValidationError):
    # A page loaded before a deploy can post a body the current API no longer accepts.
    content_type = request.headers.get("content-type", "")
    if request.method in ("POST", "PATCH") and content_type and not content_type.startswith("application/json"):
        return JSONResponse({"detail": STALE_PAGE}, status_code=400)
    # Never echo the submitted values (they can be whole files or passwords).
    errors = [{key: value for key, value in error.items() if key in ("loc", "msg", "type")} for error in exc.errors()]
    return JSONResponse({"detail": errors}, status_code=422)
