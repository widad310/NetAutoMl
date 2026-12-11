from sqlalchemy import Column, Integer, String, DateTime, ForeignKey
from sqlalchemy.orm import relationship
from datetime import datetime
from app.core.database import Base

class NetworkScan(Base):
    __tablename__ = "network_scans"

    id = Column(Integer, primary_key=True, index=True)
    target = Column(String, index=True)              # e.g., 192.168.1.0/24
    scan_type = Column(String, default="ping")        # ping, quick, full
    status = Column(String, default="running")        # running, success, failed
    started_at = Column(DateTime, default=datetime.utcnow)
    finished_at = Column(DateTime, nullable=True)
    hosts_found = Column(Integer, default=0)
    error = Column(String, nullable=True)

    results = relationship("ScanResult", back_populates="scan", cascade="all, delete-orphan")


class ScanResult(Base):
    __tablename__ = "scan_results"

    id = Column(Integer, primary_key=True, index=True)
    scan_id = Column(Integer, ForeignKey("network_scans.id"))
    ip_address = Column(String, index=True)
    hostname = Column(String, default="")
    mac_address = Column(String, default="")
    vendor = Column(String, default="")
    os_family = Column(String, default="Unknown")    # Linux, Windows, Cisco, etc.
    state = Column(String, default="up")             # up, down
    open_ports = Column(String, default="[]")        # JSON string of open ports, e.g., "[22, 80]"
    matched_device_id = Column(Integer, nullable=True) # ID of device in inventory if matched
    
    scan = relationship("NetworkScan", back_populates="results")
