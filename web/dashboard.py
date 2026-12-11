from flask import Blueprint, render_template
import requests
from datetime import datetime


from app import db
from app.models import Device, NetworkScan, ConfigBackup, OperationLog

bp = Blueprint("dashboard", __name__)


@bp.route("/")
def index():
    total   = db.session.query(Device).count()
    online  = db.session.query(Device).filter_by(status="online").count()
    offline = db.session.query(Device).filter_by(status="offline").count()
    scans   = db.session.query(NetworkScan).count()
    backups = db.session.query(ConfigBackup).filter_by(status="success").count()

    # Device type distribution
    from sqlalchemy import func
    dist_rows = (
        db.session.query(Device.device_type, func.count(Device.id))
        .group_by(Device.device_type)
        .all()
    )
    distribution = {row[0]: row[1] for row in dist_rows}

    operations = db.session.query(OperationLog).order_by(OperationLog.created_at.desc()).limit(8).all()

    # --- ML predictions for sidebar ---
    predictions = []
    try:
        # backend FastAPI should run on localhost:8000
        resp = requests.post(
            "http://127.0.0.1:8000/api/v1/ml/predict-dashboard",
            json={"top_n": 5},
            timeout=3,
        )
        if resp.ok:
            predictions = resp.json().get("predictions", [])
    except Exception:
        # Fail silently: dashboard still renders
        predictions = []

    # --- Telemetry (resources + traffic) ---
    # Realtime telemetry is best-effort; if psutil is missing or any error occurs,
    # we fallback to deterministic demo values.
    resource_utilization = {"cpu": 0, "memory": 0, "interface": 0}
    traffic_series = []

    try:
        import psutil  # type: ignore

        # CPU & memory on the host running Flask
        cpu_pct = psutil.cpu_percent(interval=0.2)
        mem_pct = psutil.virtual_memory().percent

        # Rough interface utilization: sample network bytes per second and normalize
        io1 = psutil.net_io_counters()
        # short sampling window
        import time
        time.sleep(0.2)
        io2 = psutil.net_io_counters()
        bytes_sent = max(0, io2.bytes_sent - io1.bytes_sent)
        bytes_recv = max(0, io2.bytes_recv - io1.bytes_recv)
        total_bps = bytes_sent + bytes_recv

        # normalize to percentage using a soft cap (e.g., 100 Mbps)
        iface_pct = min(100.0, (total_bps * 8.0) / 100_000_00 * 100.0)

        resource_utilization = {
            "cpu": round(cpu_pct),
            "memory": round(mem_pct),
            "interface": round(iface_pct),
        }

        # Traffic series (last 24 points) based on current snapshot with small deterministic wobble
        # NOTE: without per-interface historical sampling we approximate a curve.
        now = int(datetime.utcnow().timestamp())
        traffic_series = []
        for i in range(24):
            hour = (i * 1) % 24
            # wobble deterministic: use i and current percents
            entrant = int(500 + resource_utilization["cpu"] * 8 + (i - 12) * 6)
            sortant = int(450 + resource_utilization["memory"] * 7 + (12 - i) * 5)
            entrant = max(0, entrant)
            sortant = max(0, sortant)
            traffic_series.append({"hour": f"{hour:02d}h", "entrant": entrant, "sortant": sortant})

    except Exception:
        # deterministic fallback
        resource_utilization = {"cpu": 32, "memory": 61, "interface": 48}
        traffic_series = [
            {"hour": f"{i:02d}h", "entrant": 800 + i * 7, "sortant": 650 + i * 5}
            for i in range(24)
        ]

    stats = dict(
        total=total, online=online, offline=offline,
        scans_run=scans, backups=backups,
        distribution=distribution,
        resource_utilization=resource_utilization,
        traffic_series=traffic_series,
    )


    return render_template(
        "dashboard.html",
        stats=stats,
        operations=operations,
        predictions=predictions,
        active="dashboard",
    )
