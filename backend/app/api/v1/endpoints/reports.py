from datetime import date, datetime, time
from io import BytesIO
from xml.sax.saxutils import escape

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from fastapi.responses import StreamingResponse
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from app.core.database import get_db
from app.models.device import Device
from app.models.scan import NetworkScan
from app.models.ssh import OperationLog


router = APIRouter()


def _period_bounds(start_date: date | None, end_date: date | None):
    if start_date and end_date and start_date > end_date:
        raise HTTPException(status_code=422, detail="start_date must not be after end_date")
    return (
        datetime.combine(start_date, time.min) if start_date else None,
        datetime.combine(end_date, time.max) if end_date else None,
    )


def _apply_period(query, column, start_at, end_at):
    if start_at:
        query = query.filter(column >= start_at)
    if end_at:
        query = query.filter(column <= end_at)
    return query


@router.get("/reports")
def get_reports(
    start_date: date | None = Query(default=None),
    end_date: date | None = Query(default=None),
    db: Session = Depends(get_db),
):
    """Return inventory and operation statistics for the reports page."""
    start_at, end_at = _period_bounds(start_date, end_date)

    devices = db.query(Device).all()
    scans = _apply_period(db.query(NetworkScan), NetworkScan.started_at, start_at, end_at).all()
    operations_query = _apply_period(db.query(OperationLog), OperationLog.created_at, start_at, end_at)
    operations = (
        operations_query
        .order_by(OperationLog.created_at.desc())
        .limit(50)
        .all()
    )
    backup_operations = operations_query.filter(OperationLog.op_type == "backup").all()

    device_types: dict[str, int] = {}
    for device in devices:
        device_types[device.device_type] = device_types.get(device.device_type, 0) + 1

    return {
        "schema_version": "1.0",
        "start_date": start_date.isoformat() if start_date else None,
        "end_date": end_date.isoformat() if end_date else None,
        "total_devices": len(devices),
        "online_devices": sum(device.status == "online" for device in devices),
        "offline_devices": sum(device.status == "offline" for device in devices),
        "total_scans": len(scans),
        "success_scans": sum(scan.status == "success" for scan in scans),
        "failed_scans": sum(scan.status == "failed" for scan in scans),
        "total_backups": len(backup_operations),
        "success_backups": sum(op.status == "success" for op in backup_operations),
        "failed_backups": sum(op.status == "failed" for op in backup_operations),
        "device_types": device_types,
        "recent_operations": [
            {
                "id": operation.id,
                "op_type": operation.op_type,
                "status": operation.status,
                "title": operation.title,
                "created_at": operation.created_at,
            }
            for operation in operations
        ],
    }


@router.get("/reports/pdf")
def download_report_pdf(
    start_date: date | None = Query(default=None),
    end_date: date | None = Query(default=None),
    db: Session = Depends(get_db),
):
    """Generate a polished PDF report from the current NetAutoML data."""
    start_at, end_at = _period_bounds(start_date, end_date)
    devices = db.query(Device).order_by(Device.name).all()
    scans = _apply_period(db.query(NetworkScan), NetworkScan.started_at, start_at, end_at).order_by(NetworkScan.started_at.desc()).all()
    operations = _apply_period(db.query(OperationLog), OperationLog.created_at, start_at, end_at).order_by(OperationLog.created_at.desc()).limit(50).all()

    buffer = BytesIO()
    document = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        rightMargin=16 * mm,
        leftMargin=16 * mm,
        topMargin=18 * mm,
        bottomMargin=16 * mm,
        title="Rapport NetAutoML",
        author="NetAutoML",
    )
    styles = getSampleStyleSheet()
    styles.add(ParagraphStyle(name="ReportTitle", parent=styles["Title"], fontName="Helvetica-Bold", fontSize=22, textColor=colors.HexColor("#083344"), alignment=TA_CENTER, spaceAfter=5 * mm))
    styles.add(ParagraphStyle(name="Section", parent=styles["Heading2"], fontName="Helvetica-Bold", fontSize=13, textColor=colors.HexColor("#0E7490"), spaceBefore=5 * mm, spaceAfter=3 * mm))
    styles.add(ParagraphStyle(name="Small", parent=styles["BodyText"], fontSize=8, leading=10, textColor=colors.HexColor("#334155")))

    period = "Toutes les données"
    if start_date or end_date:
        period = f"Période : {start_date.isoformat() if start_date else 'début'} au {end_date.isoformat() if end_date else 'aujourd’hui'}"

    story = [
        Paragraph("NetAutoML", styles["ReportTitle"]),
        Paragraph("Rapport de supervision réseau", styles["Heading1"]),
        Paragraph(f"{escape(period)}<br/>Généré le {datetime.now().strftime('%d/%m/%Y à %H:%M')}", styles["Small"]),
        Spacer(1, 5 * mm),
    ]

    online = sum(device.status == "online" for device in devices)
    failed_scans = sum(scan.status == "failed" for scan in scans)
    summary = [
        ["Équipements", "En ligne", "Hors ligne", "Scans", "Scans échoués"],
        [len(devices), online, sum(device.status == "offline" for device in devices), len(scans), failed_scans],
    ]
    summary_table = Table(summary, colWidths=[35 * mm] * 5, repeatRows=1)
    summary_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0E7490")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("BACKGROUND", (0, 1), (-1, 1), colors.HexColor("#ECFEFF")),
        ("ALIGN", (0, 0), (-1, -1), "CENTER"),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTNAME", (0, 1), (-1, 1), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 9),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E1")),
        ("TOPPADDING", (0, 0), (-1, -1), 7),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
    ]))
    story.extend([summary_table, Paragraph("Inventaire des équipements", styles["Section"])])

    inventory_rows = [["Nom", "Adresse IP", "Type", "Statut", "Console Telnet"]]
    inventory_rows.extend([
        [
            Paragraph(escape(device.name), styles["Small"]),
            device.ip_address or "Non attribuée",
            device.device_type,
            device.status,
            f"{device.telnet_host}:{device.telnet_port}" if device.telnet_port else "-",
        ]
        for device in devices
    ])
    if len(inventory_rows) == 1:
        inventory_rows.append(["Aucun équipement", "-", "-", "-", "-"])
    inventory_table = Table(inventory_rows, colWidths=[42 * mm, 34 * mm, 27 * mm, 25 * mm, 47 * mm], repeatRows=1)
    inventory_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#164E63")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 8),
        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#CBD5E1")),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F8FAFC")]),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
    ]))
    story.extend([inventory_table, Paragraph("Scans réseau", styles["Section"])])

    scan_rows = [["Date", "Cible", "Type", "Statut", "Hôtes"]]
    scan_rows.extend([[scan.started_at.strftime("%d/%m/%Y %H:%M"), scan.target, scan.scan_type, scan.status, scan.hosts_found] for scan in scans[:30]])
    if len(scan_rows) == 1:
        scan_rows.append(["Aucun scan", "-", "-", "-", "-"])
    scan_table = Table(scan_rows, colWidths=[40 * mm, 47 * mm, 28 * mm, 30 * mm, 25 * mm], repeatRows=1)
    scan_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#164E63")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 8),
        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#CBD5E1")),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F8FAFC")]),
        ("ALIGN", (4, 1), (4, -1), "CENTER"),
    ]))
    story.extend([scan_table, Paragraph("Opérations récentes", styles["Section"])])

    operation_rows = [["Date", "Type", "Statut", "Description"]]
    operation_rows.extend([
        [operation.created_at.strftime("%d/%m/%Y %H:%M"), operation.op_type, operation.status, Paragraph(escape(operation.title), styles["Small"])]
        for operation in operations
    ])
    if len(operation_rows) == 1:
        operation_rows.append(["Aucune opération", "-", "-", "-"])
    operation_table = Table(operation_rows, colWidths=[35 * mm, 22 * mm, 25 * mm, 93 * mm], repeatRows=1)
    operation_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#164E63")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 8),
        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#CBD5E1")),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F8FAFC")]),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
    ]))
    story.append(operation_table)

    def page_footer(canvas, doc):
        canvas.saveState()
        canvas.setFont("Helvetica", 8)
        canvas.setFillColor(colors.HexColor("#64748B"))
        canvas.drawString(16 * mm, 9 * mm, "NetAutoML - Rapport de supervision")
        canvas.drawRightString(A4[0] - 16 * mm, 9 * mm, f"Page {doc.page}")
        canvas.restoreState()

    document.build(story, onFirstPage=page_footer, onLaterPages=page_footer)
    buffer.seek(0)
    filename = f"netautoml-rapport-{datetime.now().strftime('%Y%m%d-%H%M')}.pdf"
    return StreamingResponse(
        buffer,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
