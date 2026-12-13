from pydantic_settings import BaseSettings
from pathlib import Path

class Settings(BaseSettings):
    # 数据库配置
    DATABASE_URL: str
    
    # JWT 配置
    SECRET_KEY: str
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 43200
    SCHOOL_EMAIL_SUFFIX: str = ""
    API_ORIGIN: str = "http://127.0.0.1:8001"

    class Config:
        env_file = str(Path(__file__).resolve().parent.parent / ".env")
        extra = "ignore"

settings = Settings()
