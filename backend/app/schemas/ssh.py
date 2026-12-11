from pydantic import BaseModel
from datetime import datetime
from typing import List, Optional

class SSHRunRequest(BaseModel):
    device_ids: List[int]
    commands: List[str]
    is_dry_run: bool = False

class SSHCommandLogResponse(BaseModel):
    id: int
    device_id: int
    device_name: str
    command: str
    output: Optional[str] = None
    error: Optional[str] = None
    status: str
    executed_at: datetime

    class Config:
        from_attributes = True

class ConfigTemplateBase(BaseModel):
    name: str
    vendor: str
    content: str
    description: Optional[str] = None

class ConfigTemplateResponse(ConfigTemplateBase):
    id: int
    created_at: datetime

    class Config:
        from_attributes = True
