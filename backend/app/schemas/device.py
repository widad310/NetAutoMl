from pydantic import BaseModel, Field
from datetime import datetime
from typing import Optional

class DeviceBase(BaseModel):
    name: str
    ip_address: Optional[str] = None
    device_type: str = "Router"
    ssh_user: Optional[str] = None
    ssh_password: Optional[str] = None
    ssh_port: int = 22

class DeviceCreate(DeviceBase):
    pass

class DeviceUpdateStatus(BaseModel):
    status: str
    risk_score: Optional[float] = None

class DeviceResponse(DeviceBase):
    id: int
    status: str
    last_seen: datetime
    risk_score: float
    telnet_host: Optional[str] = None
    telnet_port: Optional[int] = None

    class Config:
        from_attributes = True
