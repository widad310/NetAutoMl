import asyncio
import json
import os
import io
import threading
from datetime import datetime, date
from flask import Blueprint, request, jsonify, Response, abort
from sqlalchemy import func

from app import db, SessionLocal
from app.models import Device, NetworkScan, ScanResult, SSHCommand, ConfigBackup, OperationLog, ConfigTemplate
from app.services.scan_service import scan_service
from app.services.ssh_service import ssh_service
from app.services.anomaly_ml import anomaly_ml_service
from app.services.backup_service import backup_service

api_bp = Blueprint("api", __name__)


def parse_date(value):
    if not value:
        return None
    try:
        return datetime.strptime(value, "%Y-%m-%d").date()
    except ValueError:
        return None


def get_report_data(start_date=None, end_date=None):
    total_devices = db.session.query(Device).count()
    online_devices = db.session.query(Device).filter_by(status="online").count()
    offline_devices = db.session.query(Device).filter_by(status="offline").count()
    alert_devices = db.session.query(Device).filter_by(status="alert").count()

    type_rows = (
        db.session.query(Device.device_type, func.count(Device.id))
        .group_by(Device.device_type)
        .all()
    )
    device_types = {row[0]: row[1] for row in type_rows}

    scan_query = db.session.query(NetworkScan)
    backup_query = db.session.query(ConfigBackup)
    ops_query = db.session.query(OperationLog)

    if start_date:
        start_dt = datetime.combine(start_date, datetime.min.time())
        scan_query = scan_query.filter(NetworkScan.started_at >= start_dt)
        backup_query = backup_query.filter(ConfigBackup.created_at >= start_dt)
        ops_query = ops_query.filter(OperationLog.created_at >= start_dt)
    if end_date:
        end_dt = datetime.combine(end_date, datetime.max.time())
        scan_query = scan_query.filter(NetworkScan.started_at <= end_dt)
        backup_query = backup_query.filter(ConfigBackup.created_at <= end_dt)
        ops_query = ops_query.filter(OperationLog.created_at <= end_dt)

    total_scans = scan_query.count()
    success_scans = scan_query.filter_by(status="success").count()
    failed_scans = scan_query.filter_by(status="failed").count()

    total_backups = backup_query.count()
    success_backups = backup_query.filter_by(status="success").count()
    failed_backups = backup_query.filter(ConfigBackup.status != "success").count()

    recent_operations = (
        ops_query.order_by(OperationLog.created_at.desc()).limit(10).all()
    )

    return {
        "total_devices": total_devices,
        "online_devices": online_devices,
        "offline_devices": offline_devices,
        "alert_devices": alert_devices,
        "device_types": device_types,
        "total_scans": total_scans,
        "success_scans": success_scans,
        "failed_scans": failed_scans,
        "total_backups": total_backups,
        "success_backups": success_backups,
        "failed_backups": failed_backups,
        "start_date": start_date.isoformat() if start_date else None,
        "end_date": end_date.isoformat() if end_date else None,
    }, recent_operations


# ==================== DEVICES ENDPOINTS ====================

@api_bp.route("/devices", methods=["GET"])
def get_devices():
    device_type = request.args.get("device_type")
    status = request.args.get("status")
    
    query = db.session.query(Device)
    if device_type:
        query = query.filter(Device.device_type == device_type)
    if status:
        query = query.filter(Device.status == status)
        
    devices = query.order_by(Device.name).all()
    return jsonify([{
        "id": d.id,
        "name": d.name,
        "ip_address": d.ip_address,
        "device_type": d.device_type,
        "status": d.status,
        "ssh_user": d.ssh_user,
        "ssh_password": d.ssh_password,
        "ssh_port": d.ssh_port,
        "last_seen": d.last_seen.isoformat() if d.last_seen else None,
        "risk_score": d.risk_score
    } for d in devices])


@api_bp.route("/devices", methods=["POST"])
def create_device():
    data = request.json or {}
    name = data.get("name")
    ip_address = data.get("ip_address")
    device_type = data.get("device_type", "Router")
    ssh_user = data.get("ssh_user")
    ssh_password = data.get("ssh_password")
    ssh_port = int(data.get("ssh_port") or 22)

    if not name or not ip_address:
        return jsonify({"detail": "Name and IP Address are required."}), 400

    existing = db.session.query(Device).filter(
        (Device.name == name) | (Device.ip_address == ip_address)
    ).first()
    if existing:
        return jsonify({"detail": "Device with this name or IP address already exists."}), 400

    device = Device(
        name=name,
        ip_address=ip_address,
        device_type=device_type,
        ssh_user=ssh_user,
        ssh_password=ssh_password,
        ssh_port=ssh_port,
        status="offline",
        risk_score=0.0
    )
    db.session.add(device)
    db.session.commit()

    db.session.add(OperationLog(
        op_type="system",
        title=f"Équipement '{device.name}' ({device.ip_address}) ajouté à l'inventaire.",
        status="info"
    ))
    db.session.commit()

    return jsonify({
        "id": device.id,
        "name": device.name,
        "ip_address": device.ip_address,
        "device_type": device.device_type,
        "status": device.status,
        "risk_score": device.risk_score
    })


@api_bp.route("/devices/<int:device_id>", methods=["DELETE"])
def delete_device(device_id):
    device = db.session.query(Device).filter(Device.id == device_id).first()
    if not device:
        return jsonify({"detail": "Device not found"}), 404

    name = device.name
    db.session.delete(device)

    db.session.add(OperationLog(
        op_type="system",
        title=f"Équipement '{name}' supprimé de l'inventaire.",
        status="warning"
    ))
    db.session.commit()
    return jsonify({"status": "success", "message": f"Device '{name}' deleted"})


@api_bp.route("/devices/<int:device_id>/credentials", methods=["PUT"])
def update_credentials(device_id):
    device = db.session.query(Device).filter(Device.id == device_id).first()
    if not device:
        return jsonify({"detail": "Device not found"}), 404

    data = request.json or {}
    device.ssh_user = data.get("ssh_user")
    device.ssh_password = data.get("ssh_password")
    device.ssh_port = int(data.get("ssh_port") or 22)
    db.session.commit()
    return jsonify({"status": "success"})


@api_bp.route("/devices/import-scanned", methods=["POST"])
def import_scanned():
    result_id = request.args.get("result_id", type=int)
    name = request.args.get("name")
    device_type = request.args.get("device_type", "Router")

    if not result_id or not name:
        return jsonify({"detail": "result_id and name are required"}), 400

    scan_res = db.session.query(ScanResult).filter(ScanResult.id == result_id).first()
    if not scan_res:
        return jsonify({"detail": "Scan result not found"}), 404

    existing = db.session.query(Device).filter(Device.ip_address == scan_res.ip_address).first()
    if existing:
        return jsonify({"detail": "Device with this IP already exists in inventory."}), 400

    device = Device(
        name=name,
        ip_address=scan_res.ip_address,
        device_type=device_type,
        status="online",
        risk_score=10.0 if device_type == "Router" else 5.0,
        last_seen=datetime.utcnow()
    )
    db.session.add(device)
    db.session.commit()

    scan_res.matched_device_id = device.id

    db.session.add(OperationLog(
        op_type="system",
        title=f"Équipement découvert '{device.name}' ({device.ip_address}) importé dans l'inventaire.",
        status="success"
    ))
    db.session.commit()

    return jsonify({"status": "success", "device_id": device.id})


@api_bp.route("/devices/dashboard/stats", methods=["GET"])
def get_dashboard_stats():
    devices = db.session.query(Device).all()
    total = len(devices)
    online = sum(1 for d in devices if d.status == "online")
    offline = sum(1 for d in devices if d.status == "offline")
    alert = sum(1 for d in devices if d.status == "alert")

    ml_anomalies = sum(1 for d in devices if d.risk_score > 50.0)
    high_risk = sum(1 for d in devices if d.risk_score > 70.0)
    unread_alerts = db.session.query(OperationLog).filter(OperationLog.status.in_(["warning", "critical"])).count()

    high_risk_devices = (
        db.session.query(Device)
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

    recent_logs = (
        db.session.query(OperationLog)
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

    last_scan = db.session.query(OperationLog).filter(OperationLog.op_type == "scan").order_by(OperationLog.created_at.desc()).first()
    last_scan_time = last_scan.created_at.strftime("%d/%m/%Y %H:%M:%S") if last_scan else "Aucun scan"

    return jsonify({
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
    })


# ==================== SCANS ENDPOINTS ====================

@api_bp.route("/scans/start", methods=["POST"])
def start_scan():
    data = request.json or {}
    target = data.get("target")
    scan_type = data.get("scan_type", "ping")

    if not target:
        return jsonify({"detail": "Target is required"}), 400

    scan = NetworkScan(
        target=target,
        scan_type=scan_type,
        status="running",
        started_at=datetime.utcnow(),
        hosts_found=0
    )
    db.session.add(scan)
    db.session.commit()

    return jsonify({
        "id": scan.id,
        "target": scan.target,
        "scan_type": scan.scan_type,
        "status": scan.status,
        "started_at": scan.started_at.isoformat()
    })


@api_bp.route("/scans/stream/<int:scan_id>", methods=["GET"])
def stream_scan_progress(scan_id):
    db_session = SessionLocal()
    scan = db_session.query(NetworkScan).filter(NetworkScan.id == scan_id).first()
    if not scan:
        return jsonify({"detail": "Scan not found"}), 404

    if scan.status != "running":
        def single_event():
            yield "data: " + json.dumps({
                "progress": 100,
                "status": scan.status,
                "hosts_found": scan.hosts_found
            }) + "\n\n"
        return Response(single_event(), mimetype="text/event-stream")

    def event_generator():
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        try:
            gen = scan_service.run_scan(db_session, scan_id, scan.target, scan.scan_type)
            while True:
                try:
                    event = loop.run_until_complete(gen.__anext__())
                    yield f"data: {event}\n\n"
                except StopAsyncIteration:
                    break
        except Exception as e:
            yield "data: " + json.dumps({"status": "error", "error": str(e)}) + "\n\n"
        finally:
            loop.close()
            db_session.close()

    return Response(event_generator(), mimetype="text/event-stream")


@api_bp.route("/scans/history", methods=["GET"])
def get_scan_history():
    scans = db.session.query(NetworkScan).order_by(NetworkScan.started_at.desc()).all()
    return jsonify([{
        "id": s.id,
        "target": s.target,
        "scan_type": s.scan_type,
        "status": s.status,
        "started_at": s.started_at.isoformat(),
        "finished_at": s.finished_at.isoformat() if s.finished_at else None,
        "hosts_found": s.hosts_found,
        "error": s.error
    } for s in scans])


@api_bp.route("/scans/<int:scan_id>", methods=["GET"])
def get_scan_details(scan_id):
    scan = db.session.query(NetworkScan).filter(NetworkScan.id == scan_id).first()
    if not scan:
        return jsonify({"detail": "Scan not found"}), 404

    results = db.session.query(ScanResult).filter(ScanResult.scan_id == scan_id).all()
    
    return jsonify({
        "id": scan.id,
        "target": scan.target,
        "scan_type": scan.scan_type,
        "status": scan.status,
        "started_at": scan.started_at.isoformat(),
        "finished_at": scan.finished_at.isoformat() if scan.finished_at else None,
        "hosts_found": scan.hosts_found,
        "error": scan.error,
        "results": [{
            "id": r.id,
            "scan_id": r.scan_id,
            "ip_address": r.ip_address,
            "hostname": r.hostname,
            "mac_address": r.mac_address,
            "vendor": r.vendor,
            "os_family": r.os_family,
            "state": r.state,
            "open_ports": r.open_ports,
            "matched_device_id": r.matched_device_id
        } for r in results]
    })


# ==================== SSH ENDPOINTS ====================

@api_bp.route("/ssh/run-bulk", methods=["POST"])
def run_bulk_ssh():
    data = request.json or {}
    device_ids = data.get("device_ids", [])
    commands_text = data.get("commands", "")
    is_dry_run = data.get("is_dry_run", False)

    if not device_ids:
        return jsonify({"detail": "Device list cannot be empty."}), 400
    if not commands_text:
        return jsonify({"detail": "Commands cannot be empty."}), 400

    commands = [line.strip() for line in commands_text.split("\n") if line.strip()]

    results = asyncio.run(ssh_service.execute_bulk(
        db=db,
        device_ids=device_ids,
        commands=commands,
        is_dry_run=is_dry_run
    ))
    return jsonify(results)


@api_bp.route("/ssh/history", methods=["GET"])
def get_ssh_history():
    commands = db.session.query(SSHCommand).order_by(SSHCommand.executed_at.desc()).limit(100).all()
    return jsonify([{
        "id": c.id,
        "device_id": c.device_id,
        "device_name": c.device_name or (c.device.name if hasattr(c, "device") and c.device else "Unknown"),
        "command": c.command,
        "output": c.output,
        "error": c.error,
        "status": c.status,
        "executed_at": c.executed_at.isoformat()
    } for c in commands])


@api_bp.route("/ssh/templates", methods=["GET", "POST"])
def manage_templates():
    if request.method == "POST":
        data = request.json or {}
        name = data.get("name")
        vendor = data.get("vendor", "Generic")
        content = data.get("content")
        description = data.get("description", "")

        if not name or not content:
            return jsonify({"detail": "Name and content are required."}), 400

        existing = db.session.query(ConfigTemplate).filter(ConfigTemplate.name == name).first()
        if existing:
            return jsonify({"detail": "Template name already exists."}), 400

        tpl = ConfigTemplate(
            name=name,
            vendor=vendor,
            content=content,
            description=description
        )
        db.session.add(tpl)
        db.session.commit()
        return jsonify({
            "id": tpl.id,
            "name": tpl.name,
            "vendor": tpl.vendor,
            "content": tpl.content,
            "description": tpl.description
        })

    # GET: retrieve and seed if empty
    defaults = [
        ConfigTemplate(
            name="Interface Description Update",
            vendor="Cisco",
            content="interface {{ interface_name }}\n description {{ description }}\n no shutdown",
            description="Updates the description on a Cisco interface and ensures it is enabled."
        ),
        ConfigTemplate(
            name="Configure OSPF Routing",
            vendor="Cisco",
            content="router ospf {{ process_id }}\n network {{ network_ip }} {{ wildcard_mask }} area {{ area_id }}",
            description="Configures OSPF routing on Cisco devices."
        ),
        ConfigTemplate(
            name="Set Hostname and DNS",
            vendor="Juniper",
            content="set system hostname {{ host_name }}\nset system name-server {{ dns_server }}",
            description="Sets the hostname and system DNS server on Juniper devices."
        ),
        ConfigTemplate(
            name="System NTP Sync",
            vendor="Generic",
            content="ntp server {{ ntp_server }} prefer",
            description="Sets preferred NTP server for system clock synchronization."
        ),
        ConfigTemplate(
            name="Configure IP Address (Cisco)",
            vendor="Cisco",
            content="interface {{ interface_name }}\n ip address {{ ip_address }} {{ subnet_mask }}\n no shutdown",
            description="Configures the IP address on a Cisco interface and enables it."
        ),
        ConfigTemplate(
            name="Configure Static Route (Cisco)",
            vendor="Cisco",
            content="ip route {{ destination_prefix }} {{ subnet_mask }} {{ next_hop }}",
            description="Configures a static IPv4 route on Cisco devices."
        ),
        ConfigTemplate(
            name="Ping Diagnostics (Generic)",
            vendor="Generic",
            content="ping {{ target_ip }}",
            description="Executes a standard ping connection test."
        ),
        ConfigTemplate(
            name="Traceroute Diagnostics (Generic)",
            vendor="Generic",
            content="traceroute {{ target_ip }}",
            description="Traces the network hops to a destination IP address."
        )
    ]
    
    mutated = False
    for default_tpl in defaults:
        existing = db.session.query(ConfigTemplate).filter(ConfigTemplate.name == default_tpl.name).first()
        if not existing:
            db.session.add(default_tpl)
            mutated = True
    if mutated:
        db.session.commit()

    templates = db.session.query(ConfigTemplate).all()
    return jsonify([{
        "id": t.id,
        "name": t.name,
        "vendor": t.vendor,
        "content": t.content,
        "description": t.description
    } for t in templates])


@api_bp.route("/ssh/render-template", methods=["POST"])
def render_template_snippet():
    template_id = request.args.get("template_id", type=int)
    variables = request.json or {}

    tpl = db.session.query(ConfigTemplate).filter(ConfigTemplate.id == template_id).first()
    if not tpl:
        return jsonify({"detail": "Template not found"}), 404
        
    try:
        template = Template(tpl.content)
        rendered = template.render(**variables)
        commands = [line.strip() for line in rendered.split("\n") if line.strip()]
        return jsonify({"rendered_text": rendered, "commands": commands})
    except Exception as e:
        return jsonify({"detail": f"Jinja2 template rendering failed: {e}"}), 400


# ==================== ML ENDPOINTS ====================

@api_bp.route("/ml/predict-dashboard", methods=["POST"])
def predict_dashboard():
    data = request.json or {}
    top_n = data.get("top_n", 5)
    
    if top_n <= 0:
        return jsonify({"detail": "top_n must be > 0"}), 400

    predictions = anomaly_ml_service.predict_and_persist(db=db, top_n=top_n)
    return jsonify({
        "predictions": [
            {
                "device_id": p.device_id,
                "name": p.name,
                "ip_address": p.ip_address,
                "level": p.level,
                "score": int(p.score),
            }
            for p in predictions
        ]
    })


# ==================== BACKUPS ENDPOINTS ====================

@api_bp.route("/backups", methods=["GET"])
def get_backups():
    backups = db.session.query(ConfigBackup).order_by(ConfigBackup.created_at.desc()).all()
    return jsonify([{
        "id": b.id,
        "device_id": b.device_id,
        "device_name": b.device.name if b.device else "Unknown",
        "size_bytes": b.size_bytes,
        "status": b.status,
        "error": b.error,
        "created_at": b.created_at.isoformat()
    } for b in backups])


@api_bp.route("/backups/run", methods=["POST"])
def run_backup():
    data = request.json or {}
    device_id = data.get("device_id")
    if not device_id:
        return jsonify({"detail": "device_id is required"}), 400
        
    device = db.session.get(Device, int(device_id))
    if device is None:
        return jsonify({"detail": "Device not found"}), 404

    config_text, error = backup_service.backup_device(device)

    status = "failed" if error else "success"
    bkp = ConfigBackup(
        device_id=device.id,
        content=config_text,
        size_bytes=len(config_text.encode()) if config_text else 0,
        status=status,
        error=error,
    )
    db.session.add(bkp)

    title = f"Backup of {device.name}"
    title += " completed" if not error else f" failed: {error}"
    db.session.add(OperationLog(op_type="backup", title=title, status=status))
    db.session.commit()

    return jsonify({
        "id": bkp.id,
        "device_id": bkp.device_id,
        "device_name": device.name,
        "status": bkp.status,
        "size_bytes": bkp.size_bytes,
        "error": bkp.error,
        "created_at": bkp.created_at.isoformat()
    })


@api_bp.route("/backups/<int:backup_id>/download", methods=["GET"])
def download_backup(backup_id):
    bkp = db.session.get(ConfigBackup, backup_id)
    if bkp is None:
        abort(404)
    filename = f"{bkp.device.name if bkp.device else 'device'}_backup_{bkp.created_at.strftime('%Y%m%d_%H%M%S')}.txt"
    return Response(
        bkp.content or "",
        mimetype="text/plain",
        headers={"Content-Disposition": f"attachment; filename={filename}"},
    )


@api_bp.route("/backups/<int:backup_id>/view", methods=["GET"])
def view_backup(backup_id):
    bkp = db.session.get(ConfigBackup, backup_id)
    if bkp is None:
        return jsonify({"detail": "Backup not found"}), 404
    return jsonify({
        "id": bkp.id,
        "device_name": bkp.device.name if bkp.device else "Unknown",
        "content": bkp.content or "",
        "created_at": bkp.created_at.isoformat()
    })


# ==================== REPORTS ENDPOINTS ====================

@api_bp.route("/reports", methods=["GET"])
def get_reports_data():
    start_date = parse_date(request.args.get("start_date"))
    end_date = parse_date(request.args.get("end_date"))
    stats, recent_operations = get_report_data(start_date, end_date)

    return jsonify({
        "stats": stats,
        "recent_operations": [{
            "id": op.id,
            "op_type": op.op_type,
            "title": op.title,
            "status": op.status,
            "created_at": op.created_at.isoformat()
        } for op in recent_operations]
    })


@api_bp.route("/reports/pdf", methods=["GET"])
def get_reports_pdf():
    from app.py import build_pdf_report
    start_date = parse_date(request.args.get("start_date"))
    end_date = parse_date(request.args.get("end_date"))
    stats, recent_operations = get_report_data(start_date, end_date)
    
    # We build the pdf report
    pdf_buffer = build_pdf_report(stats, recent_operations)
    filename = "netautomate_report"
    if start_date or end_date:
        start_str = start_date.isoformat() if start_date else "all"
        end_str = end_date.isoformat() if end_date else "all"
        filename = f"netautomate_report_{start_str}_to_{end_str}"
        
    return Response(
        pdf_buffer.getvalue(),
        mimetype="application/pdf",
        headers={"Content-Disposition": f"attachment; filename={filename}.pdf"},
    )


# ==================== LOGS ENDPOINTS ====================

@api_bp.route("/logs", methods=["GET"])
def get_operation_logs():
    op_type = request.args.get("op_type")
    status = request.args.get("status")
    search = request.args.get("search")
    
    query = db.session.query(OperationLog)
    if op_type:
        query = query.filter(OperationLog.op_type == op_type)
    if status:
        query = query.filter(OperationLog.status == status)
    if search:
        query = query.filter(OperationLog.title.contains(search))
        
    logs = query.order_by(OperationLog.created_at.desc()).limit(150).all()
    return jsonify([{
        "id": log.id,
        "op_type": log.op_type,
        "title": log.title,
        "status": log.status,
        "created_at": log.created_at.isoformat()
    } for log in logs])
