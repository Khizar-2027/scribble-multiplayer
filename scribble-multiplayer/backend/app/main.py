from fastapi import FastAPI, Depends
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