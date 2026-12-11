from sqlalchemy import Column, Integer, String, DateTime, Float
from datetime import datetime
from app.core.database import Base

class Device(Base):
    __tablename__ = "devices"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, unique=True, index=True)
    ip_address = Column(String, unique=True, index=True)
    device_type = Column(String, default="Router")  # Router, Switch, Firewall, Server, etc.
    status = Column(String, default="offline")      # online, offline, alert
    ssh_user = Column(String, nullable=True)
    ssh_password = Column(String, nullable=True)     # Store encrypted or plain text (plaintext for GNS3/local simulations)
    ssh_port = Column(Integer, default=22)
    telnet_host = Column(String, nullable=True)
    telnet_port = Column(Integer, nullable=True)
    last_seen = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    risk_score = Column(Float, default=0.0)          # Machine Learning or health-related risk score percentage
