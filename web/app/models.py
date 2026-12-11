from datetime import datetime
from sqlalchemy import Column, Integer, String, Text, DateTime, Float, ForeignKey
from sqlalchemy.orm import relationship
from app import Base

class Device(Base):
    __tablename__ = "devices"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, unique=True, index=True)
    ip_address = Column(String, unique=True, index=True)
    device_type = Column(String, default="Router")
    status = Column(String, default="offline")
    ssh_user = Column(String, nullable=True)
    ssh_password = Column(String, nullable=True)
    ssh_port = Column(Integer, default=22)
    last_seen = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    risk_score = Column(Float, default=0.0)


class NetworkScan(Base):
    __tablename__ = "network_scans"

    id = Column(Integer, primary_key=True, index=True)
    target = Column(String, index=True)
    scan_type = Column(String, default="ping")
    status = Column(String, default="running")
    started_at = Column(DateTime, default=datetime.utcnow)
    finished_at = Column(DateTime, nullable=True)
    hosts_found = Column(Integer, default=0)
    error = Column(String, nullable=True)

    results = relationship("ScanResult", back_populates="scan", cascade="all, delete-orphan")


class ScanResult(Base):
    __tablename__ = "scan_results"

    id = Column(Integer, primary_key=True, index=True)
    scan_id = Column(Integer, ForeignKey("network_scans.id"), index=True)
    ip_address = Column(String, index=True)
    hostname = Column(String, nullable=True)
    mac_address = Column(String, default="")
    vendor = Column(String, default="")
    os_family = Column(String, default="Unknown")
    state = Column(String, default="up")
    open_ports = Column(String, default="[]")
    matched_device_id = Column(Integer, nullable=True)

    scan = relationship("NetworkScan", back_populates="results")


class SSHCommand(Base):
    __tablename__ = "ssh_commands"

    id = Column(Integer, primary_key=True, index=True)
    device_id = Column(Integer, ForeignKey("devices.id"), index=True)
    device_name = Column(String, nullable=True)
    command = Column(String)
    output = Column(Text, nullable=True)
    error = Column(Text, nullable=True)
    status = Column(String)
    executed_at = Column(DateTime, default=datetime.utcnow)


class ConfigBackup(Base):
    __tablename__ = "config_backups"

    id = Column(Integer, primary_key=True, index=True)
    device_id = Column(Integer, ForeignKey("devices.id"), index=True)
    content = Column(Text, nullable=True)
    size_bytes = Column(Integer, default=0)
    status = Column(String, default="success")
    error = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)

    device = relationship("Device", back_populates="backups")


Device.backups = relationship("ConfigBackup", back_populates="device", cascade="all, delete-orphan")


class OperationLog(Base):
    __tablename__ = "operation_logs"

    id = Column(Integer, primary_key=True, index=True)
    op_type = Column(String, index=True)
    title = Column(String)
    status = Column(String)
    created_at = Column(DateTime, default=datetime.utcnow)


class ConfigTemplate(Base):
    __tablename__ = "config_templates"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, unique=True, index=True)
    vendor = Column(String, index=True)
    content = Column(Text)
    description = Column(String, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)

