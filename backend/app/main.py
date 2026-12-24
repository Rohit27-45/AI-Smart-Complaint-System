from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.database.mongodb import (
    client,
    create_indexes,
    create_complaint_indexes
)

from app.routes.auth_routes import router as auth_router

from app.routes.complaint_routes import router as complaint_router

@asynccontextmanager
async def lifespan(app: FastAPI):

    create_indexes()

    create_complaint_indexes()

    yield


app = FastAPI(
    title="AI Smart Complaint System API",
    version="1.0.0",
    lifespan=lifespan
)


app.include_router(auth_router)
app.include_router(complaint_router)


@app.get("/")
def root():
    return {
        "message": "Welcome to AI Smart Complaint System API"
    }


@app.get("/health")
def health():
    return {
        "status": "healthy"
    }


@app.get("/db-status")
def database_status():
    try:
        client.admin.command("ping")
        return {
            "database": "Connected"
        }
    except Exception:
        return {
            "database": "Not Connected"
        }