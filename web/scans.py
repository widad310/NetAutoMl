from datetime import datetime
from flask import Blueprint, render_template, request, redirect, url_for, flash, abort
from app import db
from app.models import NetworkScan, ScanResult, OperationLog
from app.services.scan_service import scan_service

bp = Blueprint("scans", __name__)


@bp.route("/scans")
def index():
    scans = db.session.query(NetworkScan).order_by(NetworkScan.started_at.desc()).all()
    return render_template("scans.html", scans=scans, active="scans")


@bp.route("/scans/run", methods=["POST"])
def run():
    target = request.form.get("target", "").strip()
    scan_type = request.form.get("scan_type", "ping")

    if not target:
        flash("Target is required for a new scan.", "error")
        return redirect(url_for("scans.index"))

    scan = NetworkScan(target=target, scan_type=scan_type, status="running")
    db.session.add(scan)
    db.session.commit()

    results, error = scan_service.run_scan(target, scan_type)

    scan.finished_at = datetime.utcnow()

    if error:
        scan.status = "failed"
        scan.error  = error
        db.session.add(OperationLog(op_type="scan",
            title=f"Scan of {target} failed: {error}", status="failed"))
    else:
        scan.status      = "success"
        scan.hosts_found = len(results)
        for r in results:
            db.session.add(ScanResult(
                scan_id    = scan.id,
                ip_address = r["ip_address"],
                hostname   = r.get("hostname", ""),
                state      = r.get("state", "up"),
                open_ports = r.get("open_ports", "[]"),
            ))
        db.session.add(OperationLog(op_type="scan",
            title=f"Scan of {target} completed: {len(results)} hosts discovered",
            status="success"))

    db.session.commit()
    flash(f"Scan finished — {scan.hosts_found} host(s) found.", "success" if not error else "error")
    return redirect(url_for("scans.index"))


@bp.route("/scans/<int:scan_id>")
def detail(scan_id):
    scan = db.session.get(NetworkScan, scan_id)
    if scan is None:
        abort(404)
    results = db.session.query(ScanResult).filter_by(scan_id=scan_id).all()
    return render_template("scan_detail.html", scan=scan, results=results, active="scans")