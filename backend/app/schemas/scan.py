from pydantic import BaseModel, Field, field_validator
import ipaddress
from datetime import datetime
from typing import List, Optional

class ScanCreate(BaseModel):
    target: str = "192.168.1.0/24"
    scan_type: str = "ping"  # ping, quick, full

    @field_validator("target")
    @classmethod
    def validate_target(cls, value: str) -> str:
        try:
            network = ipaddress.ip_network(value.strip(), strict=False)
        except ValueError as exc:
            raise ValueError("La cible doit être une adresse IP ou un réseau CIDR valide") from exc
        if network.num_addresses > 4096:
            raise ValueError("Le réseau est trop grand (maximum /20, soit 4096 adresses)")
        return value.strip()

    @field_validator("scan_type")
    @classmethod
    def validate_scan_type(cls, value: str) -> str:
        if value not in {"ping", "quick", "full"}:
            raise ValueError("Type de scan invalide")
        return value

class ScanResultResponse(BaseModel):
    id: int
    scan_id: int
    ip_address: str
    hostname: str
    mac_address: str
    vendor: str
    os_family: str
    state: str
    open_ports: str  # JSON list
    matched_device_id: Optional[int] = None

    class Config:
        from_attributes = True

class NetworkScanResponse(BaseModel):
    id: int
    target: str
    scan_type: str
    status: str
    started_at: datetime
    finished_at: Optional[datetime] = None
    hosts_found: int
    error: Optional[str] = None
    results: List[ScanResultResponse] = Field(default_factory=list)

    class Config:
        from_attributes = True
