from fastapi import FastAPI
from app.database.mongodb import client

app = FastAPI(
    title="AI Smart Complaint System API",
    version="1.0.0"
)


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
    except Exception as e:
        return {
            "database": "Not Connected",
            "error": str(e)
        }