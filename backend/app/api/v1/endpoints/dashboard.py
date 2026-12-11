from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from typing import Any, Dict, List
from collections import deque
from datetime import datetime
from time import monotonic

from app.core.database import get_db
from app.models.device import Device
from app.models.scan import NetworkScan
from app.models.ssh import OperationLog

router = APIRouter()

_traffic_history: deque[Dict[str, Any]] = deque(maxlen=30)
_last_net_sample: tuple[float, int, int] | None = None


def _get_telemetry() -> Dict[str, Any]:
    """Return current host telemetry without inventing historical samples."""
    resource_utilization = {"cpu": 0, "memory": 0, "interface": 0}
    global _last_net_sample

    try:
        import psutil  # type: ignore
        cpu_pct = psutil.cpu_percent(interval=0.1)
        mem_pct = psutil.virtual_memory().percent
        interface_count = sum(stats.isup for stats in psutil.net_if_stats().values())
        counters = psutil.net_io_counters()
        sampled_at = monotonic()

        incoming_kbps = 0.0
        outgoing_kbps = 0.0
        if _last_net_sample is not None:
            previous_at, previous_recv, previous_sent = _last_net_sample
            elapsed = max(0.001, sampled_at - previous_at)
            incoming_kbps = max(0.0, (counters.bytes_recv - previous_recv) * 8 / elapsed / 1000)
            outgoing_kbps = max(0.0, (counters.bytes_sent - previous_sent) * 8 / elapsed / 1000)
        _last_net_sample = (sampled_at, counters.bytes_recv, counters.bytes_sent)

        _traffic_history.append({
            "hour": datetime.now().strftime("%H:%M:%S"),
            "entrant": round(incoming_kbps, 2),
            "sortant": round(outgoing_kbps, 2),
        })

        resource_utilization = {
            "cpu": round(cpu_pct),
            "memory": round(mem_pct),
            "interface": interface_count,
        }

    except Exception:
        pass

    return {
        "resource_utilization": resource_utilization,
        "traffic_series": list(_traffic_history),
        "traffic_unit": "Kbit/s",
    }


@router.get("/dashboard")
def dashboard_payload(db: Session = Depends(get_db)) -> Dict[str, Any]:
    """Single payload to feed the React dashboard."""

    devices = db.query(Device).all()
    total = len(devices)
    online = sum(1 for d in devices if d.status == "online")
    offline = sum(1 for d in devices if d.status == "offline")
    alert = sum(1 for d in devices if d.status == "alert" or d.status == "critical" or d.status == "warning")

    from sqlalchemy import func

    dist_rows = (
        db.query(Device.device_type, func.count(Device.id))
        .group_by(Device.device_type)
        .all()
    )
    distribution = {row[0]: row[1] for row in dist_rows}

    top_risk_devices = [
        {
            "id": device.id,
            "name": device.name,
            "ip_address": device.ip_address,
            "risk_score": round(device.risk_score or 0, 2),
            "status": device.status,
        }
        for device in sorted(devices, key=lambda item: item.risk_score or 0, reverse=True)[:5]
    ]

    ops = db.query(OperationLog).order_by(OperationLog.created_at.desc()).limit(10).all()
    recent_operations = [
        {
            "id": op.id,
            "op_type": op.op_type,
            "title": op.title,
            "status": op.status,
            "created_at": op.created_at.isoformat(),
        }
        for op in ops
    ]

    scans_run = db.query(NetworkScan).count()
    backups_run = 0  # backups not available in FastAPI models exposed in this module

    telemetry = _get_telemetry()

    return {
        "kpis": {
            "total": total,
            "online": online,
            "alert": alert,
            "offline": offline,
            "scans_run": scans_run,
            "backups": backups_run,
        },
        "distribution": distribution,
        "top_risk_devices": top_risk_devices,
        "risk_history": [],
        "telemetry": telemetry,
        "recent_operations": recent_operations,
    }

