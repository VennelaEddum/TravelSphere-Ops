import os
import sys
import logging
from contextlib import asynccontextmanager
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
import uvicorn
from dotenv import load_dotenv

# Ensure parent directory is on sys.path
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

# Load local configuration before importing auth and route modules. Existing
# environment variables retain precedence, and secret values are never logged.
load_dotenv(os.path.join(BASE_DIR, ".env"))

from database.create_tables import create_tables
from database.seed_data import seed_data
from database.create_auth_tables import create_auth_tables
from database.migrate_four_roles_hierarchy import migrate_database
from database.migrate_milestone2_customer_marketing import migrate_milestone2
from database.migrate_milestone2_phase1_foundation import migrate_milestone2_phase1_foundation
from database.migrate_milestone2_phase2_tour_packages import migrate_tour_packages
from database.seed_demo_users import seed_demo_users
from database.migrate_milestone3_module3 import migrate_module3
from database.migrate_module1_security import migrate_module1_security
from database.db_connection import get_connection

from datetime import datetime
from typing import Optional
from fastapi import Header, HTTPException, status

from backend.routes_auth import router as auth_router
from backend.routes_admin import router as admin_router
from backend.routes_data import router as data_router, legacy_task_router, get_auth_user
from backend.routes_customers import router as customers_router
from backend.routes_marketing import router as marketing_router
from backend.routes_notifications import router as notifications_router
from backend.routes_feedback import router as feedback_router
from backend.routes_agent import router as agent_router
from backend.routes_offers import router as offers_router
from backend.routes_module3 import router as module3_router

# Module 6 - NEXUS integration
from backend.routes_nexus import router as nexus_router
from backend.services import nexus

from backend.services.travel_reminder_service import (
    start_travel_reminder_scheduler,
    stop_travel_reminder_scheduler,
    TravelReminderService
)
from backend.routes_finance import router as finance_router
from backend.routes_reports import router as reports_router
from backend.routes_workforce import router as workforce_router
from database.migrate_module4_workforce import run_migration as run_module4_migration



@asynccontextmanager
async def lifespan(app: FastAPI):

    # Initialize database tables, migrations, and Module 6 NEXUS service
    migration_steps = [
        ("create_tables", create_tables),
        ("seed_data", seed_data),
        ("create_auth_tables", create_auth_tables),
        ("migrate_database", migrate_database),
        ("migrate_milestone2", migrate_milestone2),
        ("migrate_milestone2_phase1_foundation", migrate_milestone2_phase1_foundation),
        ("migrate_tour_packages", migrate_tour_packages),
        ("seed_demo_users", seed_demo_users),
        ("migrate_module3", migrate_module3),
        ("migrate_module1_security", migrate_module1_security),
        ("run_module4_migration", run_module4_migration),
        ("nexus.init", nexus.init),
    ]
    for step_name, step_fn in migration_steps:
        try:
            step_fn()
        except Exception as e:
            print(f"Warning during DB startup step '{step_name}': {e}")
    print("TRAVELSPHERE OPS Database initialization and migrations completed.")


    # Start automated travel reminder engine
    try:
        start_travel_reminder_scheduler(interval_seconds=3600)
        print(
            "TravelSphere automated travel reminder "
            "background scheduler started."
        )
    except Exception as e:
        print(f"Warning starting reminder scheduler: {e}")

    yield

    # Graceful shutdown of background scheduler
    try:
        await stop_travel_reminder_scheduler()
        print(
            "TravelSphere automated travel reminder "
            "background scheduler stopped."
        )
    except Exception as e:
        print(f"Warning stopping reminder scheduler: {e}")


_IS_PRODUCTION = (
    os.getenv("ENVIRONMENT", "development").strip().lower()
    == "production"
)

app = FastAPI(
    title="TRAVELSPHERE OPS – Smart Franchise Management & Performance Intelligence API",
    description=(
        "Enterprise REST API for TravelSphere Ops supporting four-role RBAC, "
        "franchise & branch level data isolation, customer engagement, "
        "and marketing intelligence."
    ),
    version="2.1.0",
    lifespan=lifespan,
    docs_url=None if _IS_PRODUCTION else "/docs",
    redoc_url=None if _IS_PRODUCTION else "/redoc",
    openapi_url=None if _IS_PRODUCTION else "/openapi.json",
)


# CORS configuration
_DEFAULT_ORIGINS = (
    "http://localhost:5173,"
    "http://127.0.0.1:5173,"
    "http://localhost:4173,"
    "http://127.0.0.1:4173"
)

ALLOWED_ORIGINS = [
    o.strip()
    for o in os.getenv(
        "CORS_ALLOWED_ORIGINS",
        _DEFAULT_ORIGINS
    ).split(",")
    if o.strip()
]

if any("*" in origin for origin in ALLOWED_ORIGINS):
    raise ValueError(
        "CORS_ALLOWED_ORIGINS must contain explicit origins, not wildcards."
    )

app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type"],
)


def _is_sensitive_path(path: str) -> bool:
    path_segments = path.strip("/").split("/")
    return (
        path_segments[0] in {"auth", "admin", "nexus"}
        or (
            path_segments[0] == "api"
            and len(path_segments) > 1
            and path_segments[1] in {"auth", "admin", "nexus"}
        )
        or (
            path_segments[0] == "api"
            and len(path_segments) > 2
            and path_segments[1] == "v1"
            and path_segments[2] in {"auth", "admin", "nexus"}
        )
    )


# Security headers middleware
@app.middleware("http")
async def add_security_headers(request, call_next):
    """Baseline hardening headers on every response."""
    response = await call_next(request)

    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["Permissions-Policy"] = (
        "camera=(), microphone=(), geolocation=()"
    )

    if _is_sensitive_path(request.url.path):
        response.headers["Cache-Control"] = "no-store"

    return response


@app.exception_handler(Exception)
async def unhandled_exception_handler(
    request: Request, exc: Exception
) -> JSONResponse:
    logging.getLogger(__name__).error(
        "Unhandled exception for %s %s",
        request.method,
        request.url.path,
        exc_info=(type(exc), exc, exc.__traceback__),
    )
    headers = {
        "X-Content-Type-Options": "nosniff",
        "X-Frame-Options": "DENY",
        "Referrer-Policy": "strict-origin-when-cross-origin",
        "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
    }
    if _is_sensitive_path(request.url.path):
        headers["Cache-Control"] = "no-store"
    return JSONResponse(
        {"detail": "Internal server error"},
        status_code=500,
        headers=headers,
    )


# Mount routes under both /api/v1 and /api
for prefix in ["/api/v1", "/api"]:
    app.include_router(auth_router, prefix=prefix)
    app.include_router(admin_router, prefix=prefix)
    app.include_router(data_router, prefix=prefix)
    app.include_router(customers_router, prefix=prefix)
    app.include_router(marketing_router, prefix=prefix)
    app.include_router(notifications_router, prefix=prefix)
    app.include_router(feedback_router, prefix=prefix)
    app.include_router(agent_router, prefix=prefix)
    app.include_router(offers_router, prefix=prefix)
    app.include_router(module3_router, prefix=prefix)
    # Module 6 - NEXUS API routes
    app.include_router(nexus_router, prefix=prefix)

# The workforce router already contains the /api/v1/workforce prefix.
app.include_router(workforce_router)

# Keep the previous unversioned task URLs as compatibility adapters.
app.include_router(legacy_task_router, prefix="/api")

# Finance has its own /finance prefix and is intentionally available under both API roots.
app.include_router(finance_router, prefix="/api/v1")
app.include_router(finance_router, prefix="/api")

# Report schedule persistence (storage only; no email delivery pipeline yet).
app.include_router(reports_router, prefix="/api/v1")
app.include_router(reports_router, prefix="/api")


@app.post("/api/v1/reminders/evaluate")
@app.post("/api/reminders/evaluate")
def evaluate_travel_reminders(
    reference_date: Optional[str] = None,
    authorization: Optional[str] = Header(None)
):
    """
    Administrator-protected endpoint to evaluate upcoming travel reminders.
    """

    user = get_auth_user(authorization)

    if user.get("role") != "Super Admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=(
                "Access Denied: Only Super Admin users are authorized "
                "to invoke manual travel reminder evaluations."
            )
        )
    ref_d = datetime.strptime(reference_date, "%Y-%m-%d").date() if reference_date else None
    return TravelReminderService.evaluate_reminders(reference_date=ref_d)


@app.get("/")
def root():
    return {
        "service": "TRAVELSPHERE OPS API",
        "tagline": "Smart Franchise Management & Performance Intelligence",
        "heading": "Manage Every Journey. Empower Every Franchise.",
        "status": "Online",
        "version": "2.0.0"
    }


@app.get("/health")
@app.get("/api/v1/health")
def health():

    try:
        conn = get_connection()
        cursor = conn.cursor()

        cursor.execute("SELECT COUNT(*) as cnt FROM franchises")
        franchises_count = cursor.fetchone()["cnt"]

        cursor.execute("SELECT COUNT(*) as cnt FROM branches")
        branches_count = cursor.fetchone()["cnt"]

        cursor.execute("SELECT COUNT(*) as cnt FROM users")
        users_count = cursor.fetchone()["cnt"]

        cursor.execute(
            "SELECT COUNT(*) as cnt FROM registration_requests"
        )
        registrations_count = cursor.fetchone()["cnt"]

        cursor.execute("SELECT COUNT(*) as cnt FROM tasks")
        tasks_count = cursor.fetchone()["cnt"]

        cursor.execute("SELECT COUNT(*) as cnt FROM bookings")
        bookings_count = cursor.fetchone()["cnt"]

        cursor.execute("SELECT COUNT(*) as cnt FROM customers")
        customers_count = cursor.fetchone()["cnt"]

        cursor.execute("SELECT COUNT(*) as cnt FROM campaigns")
        campaigns_count = cursor.fetchone()["cnt"]

        cursor.execute("SELECT COUNT(*) as cnt FROM notifications")
        notifications_count = cursor.fetchone()["cnt"]

        cursor.execute("SELECT COUNT(*) as cnt FROM customer_feedback")
        feedback_count = cursor.fetchone()["cnt"]

        cursor.execute("SELECT COUNT(*) as cnt FROM offers")
        offers_count = cursor.fetchone()["cnt"]

        conn.close()
        db_healthy = True

    except Exception:
        db_healthy = False

        (
            franchises_count,
            branches_count,
            users_count,
            registrations_count,
            tasks_count,
            bookings_count,
            customers_count,
            campaigns_count,
            notifications_count,
            feedback_count,
            offers_count
        ) = (0,) * 11

    return {
        "status": "healthy" if db_healthy else "degraded",
        "system": "TRAVELSPHERE OPS",
        "database": {
            "connected": db_healthy,
            "franchises": franchises_count,
            "branches": branches_count,
            "users": users_count,
            "registrationRequests": registrations_count,
            "tasks": tasks_count,
            "bookings": bookings_count,
            "customers": customers_count,
            "campaigns": campaigns_count,
            "notifications": notifications_count,
            "feedback": feedback_count,
            "offers": offers_count
        }
    }


if __name__ == "__main__":
    uvicorn.run(
        "backend.server:app",
        host="127.0.0.1",
        port=8000,
        reload=True
    )