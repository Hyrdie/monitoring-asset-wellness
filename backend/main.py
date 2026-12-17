from fastapi import FastAPI, Request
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
