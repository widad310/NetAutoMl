from flask import Blueprint, render_template, request, redirect, url_for, flash, Response, abort
from app import db
from app.models import Device, ConfigBackup, OperationLog
from app.services.backup_service import backup_service

bp = Blueprint("backups", __name__)


@bp.route("/backups")
def index():
    devices = db.session.query(Device).order_by(Device.name).all()
    backups = db.session.query(ConfigBackup).order_by(ConfigBackup.created_at.desc()).all()
    return render_template("backups.html", devices=devices, backups=backups, active="backups")


@bp.route("/backups/run", methods=["POST"])
def run():
    device_id = request.form.get("device_id")
    device = db.session.get(Device, int(device_id)) if device_id else None
    if device is None:
        abort(404)

    config_text, error = backup_service.backup_device(device)

    status = "failed" if error else "success"
    bkp = ConfigBackup(
        device_id  = device.id,
        content    = config_text,
        size_bytes = len(config_text.encode()) if config_text else 0,
        status     = status,
        error      = error,
    )
    db.session.add(bkp)

    title = f"Backup of {device.name}"
    title += " completed" if not error else f" failed: {error}"
    db.session.add(OperationLog(op_type="backup", title=title, status=status))
    db.session.commit()

    flash(title, "success" if not error else "error")
    return redirect(url_for("backups.index"))


@bp.route("/backups/<int:backup_id>/download")
def download(backup_id):
    bkp = db.session.get(ConfigBackup, backup_id)
    if bkp is None:
        abort(404)
    filename = f"{bkp.device.name}_backup_{bkp.created_at.strftime('%Y%m%d_%H%M%S')}.txt"
    return Response(
        bkp.content or "",
        mimetype="text/plain",
        headers={"Content-Disposition": f"attachment; filename={filename}"},
    )


@bp.route("/backups/<int:backup_id>/view")
def view_backup(backup_id):
    bkp = db.session.get(ConfigBackup, backup_id)
    if bkp is None:
        abort(404)
    return render_template("backup_view.html", backup=bkp, active="backups")