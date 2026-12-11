import os
from sqlalchemy import create_engine
from sqlalchemy.orm import scoped_session, sessionmaker, declarative_base
from flask import abort

DATABASE_URL = os.environ.get("WEB_DATABASE_URL", "sqlite:///web.db")
connect_args = {"check_same_thread": False}
engine = create_engine(DATABASE_URL, connect_args=connect_args)
SessionLocal = scoped_session(sessionmaker(autoflush=False, bind=engine))
session = SessionLocal()
Base = declarative_base()

class DB:
    session = session

db = DB()

def init_db():
    from app.models import Base as ModelsBase
    ModelsBase.metadata.create_all(bind=engine)


def get_or_404(model, object_id):
    instance = session.get(model, object_id)
    if instance is None:
        abort(404)
    return instance
