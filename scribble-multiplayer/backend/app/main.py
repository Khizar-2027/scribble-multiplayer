from fastapi import FastAPI, Depends, HTTPException
from sqlalchemy import text
from app.db.session import engine
from fastapi.middleware.cors import CORSMiddleware
from app.core.config import get_settings, Settings

app = FastAPI(
    title = get_settings().APP_NAME,
    debug = get_settings().DEBUG,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins = [get_settings().FRONTEND_URL],
    allow_credentials = True,
    allow_methods = ["*"],
    allow_headers = ["*"],
)

@app.get("/info")
async def info(settings: Settings = Depends(get_settings)):
    return {
        "app_name": settings.APP_NAME,
        "environment": settings.ENVIRONMENT,
    }


@app.get("/")
async def root():
    return {"message": "welcome to scribbles!"}

@app.get("/health")
async def health():
    return {"status": "healthy"}

@app.get("/health/ready")
def ready():
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        return {"status": "ready"}
    except Exception:
        raise HTTPException(status_code=503, detail="Service Unavailable")  