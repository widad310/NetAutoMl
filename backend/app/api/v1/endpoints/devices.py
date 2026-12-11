from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from typing import List, Dict, Any
from datetime import datetime

from app.core.database import get_db
from app.models.device import Device
from app.models.scan import ScanResult
from app.models.ssh import SSHCommandLog, OperationLog
from app.schemas.device import DeviceCreate, DeviceResponse, DeviceUpdateStatus

router = APIRouter()

@router.get("", response_model=List[DeviceResponse])
def get_devices(
    skip: int = 0,
    limit: int = 100,
    device_type: str = Query(None),
    status: str = Query(None),
    db: Session = Depends(get_db)
):
    query = db.query(Device)
    if device_type:
        query = query.filter(Device.device_type == device_type)
    if status:
        query = query.filter(Device.status == status)
    return query.offset(skip).limit(limit).all()

@router.post("", response_model=DeviceResponse)
def create_device(device_in: DeviceCreate, db: Session = Depends(get_db)):
    # Check if duplicate name or IP
    existing = db.query(Device).filter((Device.name == device_in.name) | (Device.ip_address == device_in.ip_address)).first()
    if existing:
        raise HTTPException(status_code=400, detail="Device with this name or IP address already exists.")
    
    device = Device(
        name=device_in.name,
        ip_address=device_in.ip_address,
        device_type=device_in.device_type,
        ssh_user=device_in.ssh_user,
        ssh_password=device_in.ssh_password,
        ssh_port=device_in.ssh_port,
        status="offline",
        risk_score=0.0
    )
    db.add(device)
    db.commit()
    db.refresh(device)
    
    # Log operation
    db.add(OperationLog(
        op_type="system",
        title=f"Équipement '{device.name}' ({device.ip_address}) ajouté à l'inventaire.",
        status="info"
    ))
    db.commit()
    
    return device

@router.delete("/{device_id}")
def delete_device(device_id: int, db: Session = Depends(get_db)):
    device = db.query(Device).filter(Device.id == device_id).first()
    if not device:
        raise HTTPException(status_code=404, detail="Device not found")
    
    name = device.name
    db.delete(device)
    
    # Log operation
    db.add(OperationLog(
        op_type="system",
        title=f"Équipement '{name}' supprimé de l'inventaire.",
        status="warning"
    ))
    db.commit()
    return {"status": "success", "message": f"Device '{name}' deleted"}

@router.post("/import-scanned")
def import_scanned(result_id: int, name: str, device_type: str, db: Session = Depends(get_db)):
    """Promotes a discovered host from scan results into the main device inventory."""
    scan_res = db.query(ScanResult).filter(ScanResult.id == result_id).first()
    if not scan_res:
        raise HTTPException(status_code=404, detail="Scan result not found")
        
    # Check if IP already in inventory
    existing = db.query(Device).filter(Device.ip_address == scan_res.ip_address).first()
    if existing:
        raise HTTPException(status_code=400, detail="Device with this IP already exists in inventory.")
        
    # Create inventory device
    device = Device(
        name=name,
        ip_address=scan_res.ip_address,
        device_type=device_type,
        status="online",
        risk_score=10.0 if device_type == "Router" else 5.0, # Baseline risk score
        last_seen=datetime.utcnow()
    )
    db.add(device)
    db.commit()
    db.refresh(device)
    
    # Link scan result
    scan_res.matched_device_id = device.id
    
    # Log operation
    db.add(OperationLog(
        op_type="system",
        title=f"Équipement découvert '{device.name}' ({device.ip_address}) importé dans l'inventaire.",
        status="success"
    ))
    db.commit()
    
    return {"status": "success", "device_id": device.id}

@router.get("/dashboard/stats")
def get_dashboard_stats(db: Session = Depends(get_db)):
    """Returns the 7 KPIs, top 5 high-risk devices, and top 5 recent alerts."""
    devices = db.query(Device).all()
    
    total = len(devices)
    online = sum(1 for d in devices if d.status == "online")
    offline = sum(1 for d in devices if d.status == "offline")
    alert = sum(1 for d in devices if d.status == "alert")
    
    # Hardcoded or simulated KPI metrics for ML anomalies, high risk, and unread alerts
    ml_anomalies = sum(1 for d in devices if d.risk_score > 50.0)
    high_risk = sum(1 for d in devices if d.risk_score > 70.0)
    unread_alerts = db.query(OperationLog).filter(OperationLog.status.in_(["warning", "critical"])).count()
    
    # Fetch 5 highest risk devices
    high_risk_devices = (
        db.query(Device)
        .order_by(Device.risk_score.desc())
        .limit(5)
        .all()
    )
    
    risk_list = [
        {
            "id": d.id,
            "name": d.name,
            "ip_address": d.ip_address,
            "risk_score": int(d.risk_score)
        }
        for d in high_risk_devices
    ]
    
    # Fetch 5 recent operation logs (alerts)
    recent_logs = (
        db.query(OperationLog)
        .order_by(OperationLog.created_at.desc())
        .limit(5)
        .all()
    )
    
    alerts_list = [
        {
            "id": log.id,
            "op_type": log.op_type,
            "title": log.title,
            "status": log.status,
            "created_at": log.created_at.strftime("%d/%m/%Y %H:%M:%S")
        }
        for log in recent_logs
    ]
    
    # Get last scan time
    last_scan = db.query(OperationLog).filter(OperationLog.op_type == "scan").order_by(OperationLog.created_at.desc()).first()
    last_scan_time = last_scan.created_at.strftime("%d/%m/%Y %H:%M:%S") if last_scan else "Aucun scan"

    return {
        "kpis": {
            "total": total,
            "online": online,
            "alert": alert,
            "offline": offline,
            "ml_anomalies": ml_anomalies,
            "high_risk": high_risk,
            "unread_alerts": unread_alerts,
            "last_scan_time": last_scan_time
        },
        "high_risk_devices": risk_list,
        "recent_alerts": alerts_list
    }

from pydantic import BaseModel

class CredentialsUpdate(BaseModel):
    ssh_user: str
    ssh_password: str
    ssh_port: int

@router.put("/{device_id}/credentials")
def update_credentials(device_id: int, creds: CredentialsUpdate, db: Session = Depends(get_db)):
    device = db.query(Device).filter(Device.id == device_id).first()
    if not device:
        raise HTTPException(status_code=404, detail="Device not found")
    device.ssh_user = creds.ssh_user
    device.ssh_password = creds.ssh_password
    device.ssh_port = creds.ssh_port
    db.commit()
    return {"status": "success"}
