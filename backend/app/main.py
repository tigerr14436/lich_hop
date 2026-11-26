from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api import (
    appointments,
    auth,
    availability,
    classes,
    health,
    imports,
    meetings,
    notifications,
    students,
    users,
)
from app.core.config import get_settings
from app.core.errors import DomainError
from app.services.scheduler import start_scheduler

settings = get_settings()


@asynccontextmanager
async def lifespan(_: FastAPI):
    scheduler = start_scheduler() if settings.scheduler_enabled else None
    yield
    if scheduler:
        scheduler.shutdown(wait=False)


app = FastAPI(
    title=settings.app_name,
    version="0.6.0",
    docs_url="/api/docs",
    openapi_url="/api/openapi.json",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

for r in (
    health.router, auth.router, users.router, users.teachers_router,
    classes.router, availability.router, appointments.router, meetings.router,
    notifications.router, students.router, students.me_router, imports.router,
):
    app.include_router(r, prefix="/api")


@app.exception_handler(DomainError)
async def domain_error_handler(_: Request, exc: DomainError) -> JSONResponse:
    return JSONResponse(status_code=exc.status_code, content={"detail": exc.message})
