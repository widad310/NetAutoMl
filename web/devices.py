from flask import Blueprint, render_template, request, redirect, url_for, flash, jsonify, abort
from app import db
from app.models import Device, OperationLog
from app.services.gns3 import gns3

bp = Blueprint("devices", __name__)


@bp.route("/devices")
def index():
    devices = db.session.query(Device).order_by(Device.name).all()
    return render_template("devices.html", devices=devices, active="devices")


@bp.route("/devices/add", methods=["POST"])
def add():
    d = Device(
        name         = request.form["name"],
        ip_address   = request.form["ip_address"],
        device_type  = request.form.get("device_type", "Router"),
        ssh_user     = request.form.get("ssh_user") or None,
        ssh_password = request.form.get("ssh_password") or None,
        ssh_port     = int(request.form.get("ssh_port") or 22),
    )
    db.session.add(d)
    db.session.commit()
    db.session.add(OperationLog(op_type="system", title=f"Device '{d.name}' added", status="info"))
    db.session.commit()
    flash(f"Device '{d.name}' added.", "success")
    return redirect(url_for("devices.index"))


@bp.route("/devices/<int:device_id>/edit", methods=["POST"])
def edit(device_id):
    d = db.session.get(Device, device_id)
    if d is None:
        abort(404)
    d.name         = request.form.get("name", d.name)
    d.ip_address   = request.form.get("ip_address", d.ip_address)
    d.device_type  = request.form.get("device_type", d.device_type)
    d.ssh_user     = request.form.get("ssh_user") or None
    d.ssh_password = request.form.get("ssh_password") or None
    d.ssh_port     = int(request.form.get("ssh_port") or d.ssh_port or 22)
    db.session.commit()
    db.session.add(OperationLog(op_type="system", title=f"Device '{d.name}' updated", status="info"))
    db.session.commit()
    flash(f"Device '{d.name}' updated.", "success")
    return redirect(url_for("devices.index"))


@bp.route("/devices/<int:device_id>/delete", methods=["POST"])
def delete(device_id):
    d = db.session.get(Device, device_id)
    if d is None:
        abort(404)
    name = d.name
    db.session.delete(d)
    db.session.commit()
    db.session.add(OperationLog(op_type="system", title=f"Device '{name}' deleted", status="warning"))
    db.session.commit()
    flash(f"Device '{name}' deleted.", "warning")
    return redirect(url_for("devices.index"))


@bp.route("/devices/sync-gns3", methods=["POST"])
def sync_gns3():
    project_id = request.form.get("project_id", "").strip()
    if not project_id:
        # Try to pick the first available project
        projects, err = gns3.get_projects()
        if err:
            flash(f"GNS3 error: {err}", "error")
            return redirect(url_for("devices.index"))
        if not projects:
            flash("No GNS3 projects found.", "warning")
            return redirect(url_for("devices.index"))
        project_id = projects[0]["project_id"]

    added, updated, err = gns3.sync_devices(project_id, db, Device, OperationLog)
    if err:
        flash(f"Sync failed: {err}", "error")
    else:
        flash(f"GNS3 sync done — {added} added, {updated} updated.", "success")
    return redirect(url_for("devices.index"))