from sqlalchemy import create_engine
from app.core.config import get_settings

settings = get_settings()

engine = create_engine(
    settings.DATABASE_URL,
    connect_args={"connect_timeout": 10},
    pool_pre_ping = True
    )