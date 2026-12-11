import os
from pathlib import Path
from pydantic_settings import BaseSettings

BACKEND_DIR = Path(__file__).resolve().parents[2]

class Settings(BaseSettings):
    PROJECT_NAME: str = "NetAutoML"
    API_V1_STR: str = "/api/v1"
    DATABASE_URL: str = f"sqlite:///{(BACKEND_DIR / 'netautoml.db').as_posix()}"
    
    class Config:
        case_sensitive = True

settings = Settings()
