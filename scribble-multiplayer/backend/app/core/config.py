from pydantic_settings import BaseSettings, SettingsConfigDict
from typing import Literal
from functools import lru_cache

class Settings(BaseSettings):
    APP_NAME: str = "Scribble"
    DEBUG: bool = True
    ENVIRONMENT: Literal["development", "production"] = "development"
    DATABASE_URL: str
    SECRET_KEY: str
    FRONTEND_URL: str = "http://localhost:3000"

    model_config = SettingsConfigDict(
        env_file = ".env",
        env_file_encoding = "utf-8",
        case_sensitive = False,
        extra = "ignore",
    )

@lru_cache()
def get_settings() -> Settings:
    return Settings()