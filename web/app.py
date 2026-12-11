import io
import os
import secrets
from datetime import datetime
from flask import Flask, render_template, request, Response
from reportlab.lib.pagesizes import letter
from reportlab.lib.units import inch
from reportlab.pdfgen import canvas
from app import db, init_db
from app.models import Device, NetworkScan, OperationLog, ConfigBackup

app = Flask(__name__, static_folder="static", template_folder="templates")
app.secret_key = os.environ.get("FLASK_SECRET_KEY", secrets.token_hex(16))

init_db()


def parse_date(value):
    if not value:
        return None
    try:
        return datetime.strptime(value, "%Y-%m-%d").date()
    except ValueError:
        return None


def get_report_data(start_date=None, end_date=None):
    from sqlalchemy import func

    total_devices = db.session.query(Device).count()
    online_devices = db.session.query(Device).filter_by(status="online").count()
    offline_devices = db.session.query(Device).filter_by(status="offline").count()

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
        "device_types": device_types,
        "total_scans": total_scans,
        "success_scans": success_scans,
        "failed_scans": failed_scans,
        "total_backups": total_backups,
        "success_backups": success_backups,
        "failed_backups": failed_backups,
        "start_date": start_date,
        "end_date": end_date,
    }, recent_operations


def build_pdf_report(stats, recent_operations):
    def rgb(hex_value):
        return tuple(int(hex_value[i:i+2], 16) / 255 for i in range(0, 6, 2))

    accent = rgb("2dd4bf")
    accent2 = rgb("38bdf8")
    dark = rgb("0f172a")
    grey = rgb("f7fafc")
    light_grey = rgb("f1f5f9")

    buffer = io.BytesIO()
    page = canvas.Canvas(buffer, pagesize=letter)
    width, height = letter
    margin = inch

    # Header background and brand mark
    page.setFillColorRGB(*accent)
    page.rect(0, height - 96, width, 96, fill=1, stroke=0)

    page.setFillColorRGB(1, 1, 1)
    page.setFont("Helvetica-Bold", 24)
    page.drawString(margin, height - 54, "NetAutomate Report")

    page.setFont("Helvetica", 10)
    page.drawString(margin, height - 70, "Professional network automation analytics")
    page.drawRightString(width - margin, height - 54, datetime.utcnow().strftime("Generated %Y-%m-%d %H:%M UTC"))

    # Logo badge
    logo_x = width - margin - 56
    logo_y = height - 60
    page.setFillColorRGB(*accent2)
    page.circle(logo_x, logo_y, 22, fill=1, stroke=0)
    page.setFillColorRGB(1, 1, 1)
    page.setFont("Helvetica-Bold", 14)
    page.drawCentredString(logo_x, logo_y + 4, "NA")
    page.setFont("Helvetica", 7)
    page.drawCentredString(logo_x, logo_y - 8, "NetAutomate")

    y = height - 120
    section_gap = 16

    # Summary cards
    card_width = (width - margin * 2 - section_gap * 2) / 3
    card_height = 72

    cards = [
        ("Devices", f"{stats['total_devices']} total", f"{stats['online_devices']} online", f"{stats['offline_devices']} offline", accent2),
        ("Scans", f"{stats['total_scans']} total", f"{stats['success_scans']} success", f"{stats['failed_scans']} failed", accent),
        ("Backups", f"{stats['total_backups']} total", f"{stats['success_backups']} success", f"{stats['failed_backups']} failed", dark),
    ]

    x = margin
    for title, line1, line2, line3, color in cards:
        page.setFillColorRGB(*light_grey)
        page.roundRect(x, y - card_height, card_width, card_height, 8, fill=1, stroke=0)
        page.setFillColorRGB(*color)
        page.roundRect(x, y - 12, 50, 8, 4, fill=1, stroke=0)
        page.setFillColorRGB(*dark)
        page.setFont("Helvetica-Bold", 11)
        page.drawString(x + 8, y - 24, title)
        page.setFont("Helvetica", 10)
        page.drawString(x + 8, y - 38, line1)
        page.drawString(x + 8, y - 52, line2)
        page.drawString(x + 8, y - 66, line3)
        x += card_width + section_gap

    y -= card_height + 32

    # Device type distribution
    page.setFillColorRGB(*dark)
    page.setFont("Helvetica-Bold", 14)
    page.drawString(margin, y, "Device type distribution")
    y -= 18
    page.setStrokeColorRGB(*light_grey)
    page.setLineWidth(0.5)
    page.line(margin, y, width - margin, y)
    y -= 16
    page.setFillColorRGB(0.1, 0.16, 0.26)
    page.setFont("Helvetica", 10)
    for device_type, count in stats["device_types"].items():
        if y < margin + 100:
            page.showPage()
            y = height - margin
        page.drawString(margin, y, f"• {device_type}: {count}")
        y -= 14

    y -= 12
    if y < margin + 160:
        page.showPage()
        y = height - margin

    # Recent operations
    page.setFillColorRGB(*dark)
    page.setFont("Helvetica-Bold", 14)
    page.drawString(margin, y, "Recent operations")
    y -= 20
    page.setStrokeColorRGB(*light_grey)
    page.line(margin, y, width - margin, y)
    y -= 14
    page.setFont("Helvetica", 9)

    for op in recent_operations:
        status_label = op.status.capitalize()
        line = f"{op.created_at.strftime('%Y-%m-%d %H:%M')} — [{status_label}] {op.title}"
        if y < margin + 40:
            page.showPage()
            y = height - margin
            page.setFillColorRGB(*dark)
            page.setFont("Helvetica-Bold", 14)
            page.drawString(margin, y, "Recent operations")
            y -= 20
            page.setStrokeColorRGB(*light_grey)
            page.line(margin, y, width - margin, y)
            y -= 14
            page.setFont("Helvetica", 9)
        page.drawString(margin, y, line)
        y -= 14

    # Footer
    page.setFont("Helvetica", 8)
    page.setFillColorRGB(0.4, 0.4, 0.4)
    page.drawCentredString(width / 2, margin / 2, "NetAutomate — Network automation report generated by NetAutomate")

    page.save()
    buffer.seek(0)
    return buffer


def seed_db():
    if db.session.query(Device).count() == 0:
        sample_devices = [
            {"name": "core-router-01", "ip_address": "192.168.1.1", "device_type": "Router", "status": "online"},
            {"name": "dist-switch-02", "ip_address": "192.168.1.2", "device_type": "Switch", "status": "online"},
            {"name": "dist-switch-03", "ip_address": "192.168.1.3", "device_type": "Switch", "status": "offline"},
            {"name": "fw-perimeter-01", "ip_address": "192.168.1.10", "device_type": "Firewall", "status": "online"},
            {"name": "app-server-01", "ip_address": "192.168.1.20", "device_type": "Server", "status": "online"},
        ]
        for device in sample_devices:
            db.session.add(Device(**device))

    if db.session.query(NetworkScan).count() == 0:
        db.session.add(NetworkScan(target="192.168.1.0/24", scan_type="ping", status="success", hosts_found=0))
        db.session.add(NetworkScan(target="10.0.0.0/24", scan_type="quick", status="success", hosts_found=3))

    if db.session.query(OperationLog).count() == 0:
        db.session.add(OperationLog(op_type="scan", title="Scan of 192.168.1.0/24 completed: 0 hosts discovered", status="success"))
        db.session.add(OperationLog(op_type="command", title="Command \"show version\" on dist-switch-03: Timed out while waiting for handshake", status="failed"))
        db.session.add(OperationLog(op_type="command", title="Command \"show interfaces\" on dist-switch-03: Timed out while waiting for handshake", status="failed"))
        db.session.add(OperationLog(op_type="backup", title="Backup of core-router-01 completed successfully", status="success"))

    if db.session.query(ConfigBackup).count() == 0:
        device = db.session.query(Device).filter_by(name="core-router-01").first()
        if device:
            db.session.add(ConfigBackup(device_id=device.id, content="! Sample backup config\n", size_bytes=23, status="success"))

    db.session.commit()


seed_db()

from devices import bp as devices_bp
from scans import bp as scans_bp
from ssh import bp as ssh_bp
from dashboard import bp as dashboard_bp
from backup import bp as backups_bp

app.register_blueprint(dashboard_bp)
app.register_blueprint(devices_bp)
app.register_blueprint(scans_bp)
app.register_blueprint(ssh_bp)
app.register_blueprint(backups_bp)


@app.route("/reports")
def reports_page():
    start_date = parse_date(request.args.get("start_date"))
    end_date = parse_date(request.args.get("end_date"))
    stats, recent_operations = get_report_data(start_date, end_date)

    return render_template(
        "reports.html",
        active="reports",
        stats=stats,
        recent_operations=recent_operations,
    )


@app.route("/reports/pdf")
def reports_pdf():
    start_date = parse_date(request.args.get("start_date"))
    end_date = parse_date(request.args.get("end_date"))
    stats, recent_operations = get_report_data(start_date, end_date)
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


@app.route("/logs")
def logs_page():
    return render_template("logs.html", active="logs")


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5050, debug=True)