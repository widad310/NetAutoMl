from fastapi import APIRouter, FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.v1.endpoints import dashboard, devices, gns3, ml, reports, scans, ssh
from app.core.config import settings
from app.core.database import Base, engine
from sqlalchemy import inspect, text


Base.metadata.create_all(bind=engine)

# Lightweight SQLite migration for existing local databases.
with engine.begin() as connection:
    device_columns = {column["name"] for column in inspect(engine).get_columns("devices")}
    if "telnet_host" not in device_columns:
        connection.execute(text("ALTER TABLE devices ADD COLUMN telnet_host VARCHAR"))
    if "telnet_port" not in device_columns:
        connection.execute(text("ALTER TABLE devices ADD COLUMN telnet_port INTEGER"))

app = FastAPI(
    title=settings.PROJECT_NAME,
    openapi_url=f"{settings.API_V1_STR}/openapi.json",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Demo records must never be inserted automatically. Inventory data now comes
# exclusively from scans, GNS3 synchronization, or manual device creation.
api_router = APIRouter()
api_router.include_router(devices.router, prefix="/devices", tags=["devices"])
api_router.include_router(scans.router, prefix="/scans", tags=["scans"])
api_router.include_router(ssh.router, prefix="/ssh", tags=["ssh"])
api_router.include_router(ml.router, prefix="/ml", tags=["ml"])
api_router.include_router(dashboard.router, tags=["dashboard"])
api_router.include_router(gns3.router, tags=["gns3"])
api_router.include_router(reports.router, tags=["reports"])
app.include_router(api_router, prefix=settings.API_V1_STR)


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("app.main:app", host="127.0.0.1", port=8000, reload=True)
