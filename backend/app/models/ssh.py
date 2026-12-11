from sqlalchemy import Column, Integer, String, Text, DateTime, ForeignKey
from datetime import datetime
from app.core.database import Base

class SSHCommandLog(Base):
    __tablename__ = "ssh_command_logs"

    id = Column(Integer, primary_key=True, index=True)
    device_id = Column(Integer, index=True)
    device_name = Column(String)
    command = Column(String)
    output = Column(Text, nullable=True)
    error = Column(Text, nullable=True)
    status = Column(String)                           # success, failed
    executed_at = Column(DateTime, default=datetime.utcnow)


class ConfigTemplate(Base):
    __tablename__ = "config_templates"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, unique=True, index=True)   # e.g., "Cisco Basic OSPF"
    vendor = Column(String, index=True)               # Cisco, Juniper, Generic
    content = Column(Text)                           # Jinja2 template content
    description = Column(String, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)


class OperationLog(Base):
    __tablename__ = "operation_logs"

    id = Column(Integer, primary_key=True, index=True)
    op_type = Column(String, index=True)              # scan, command, backup, system, ml
    title = Column(String)
    status = Column(String)                           # success, failed, info, warning, critical
    created_at = Column(DateTime, default=datetime.utcnow)
