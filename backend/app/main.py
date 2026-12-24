"""ClaimKit AI - FastAPI application entrypoint.  Run: uvicorn app.main:app --reload --port 8000"""
from __future__ import annotations

import httpx
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.routes import router
from app.core.config import settings

app = FastAPI(title="ClaimKit AI API", version="0.1.0", description="Every Claim Needs Evidence - evidence intelligence for consumer disputes.")

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=False,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
    allow_headers=["Authorization", "Content-Type"],
)


@app.middleware("http")
async def security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("Referrer-Policy", "no-referrer")
    response.headers.setdefault("Cache-Control", "no-store")
    return response


def _cors_headers(request: Request) -> dict[str, str]:
    origin = request.headers.get("origin", "")
    if origin and origin in settings.cors_origins:
        return {"Access-Control-Allow-Origin": origin, "Vary": "Origin"}
    return {}


@app.exception_handler(httpx.TimeoutException)
async def upstream_timeout(request: Request, exc: httpx.TimeoutException) -> JSONResponse:  # noqa: ARG001
    return JSONResponse(
        status_code=503,
        content={"detail": "External storage or database service timed out. Please retry shortly."},
        headers=_cors_headers(request),
    )


@app.exception_handler(httpx.RequestError)
async def upstream_connect_error(request: Request, exc: httpx.RequestError) -> JSONResponse:  # noqa: ARG001
    return JSONResponse(
        status_code=503,
        content={"detail": "External storage or database service is temporarily unreachable."},
        headers=_cors_headers(request),
    )


@app.exception_handler(httpx.HTTPStatusError)
async def upstream_status_error(request: Request, exc: httpx.HTTPStatusError) -> JSONResponse:  # noqa: ARG001
    return JSONResponse(
        status_code=502,
        content={"detail": "External storage or database service returned an error."},
        headers=_cors_headers(request),
    )


@app.exception_handler(Exception)
async def unhandled(request: Request, exc: Exception) -> JSONResponse:  # noqa: ARG001
    # Never leak stack traces or file paths to clients.
    return JSONResponse(status_code=500, content={"detail": "Internal server error"}, headers=_cors_headers(request))


app.include_router(router)


@app.get("/")
def root() -> dict:
    return {"name": "ClaimKit AI API", "docs": "/docs", "health": "/api/health"}
