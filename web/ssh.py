from flask import Blueprint, render_template, request, redirect, url_for, flash, abort
from app import db
from app.models import Device, SSHCommand, OperationLog
from app.services.ssh_service import ssh_service

bp = Blueprint("ssh", __name__)


@bp.route("/ssh")
def index():
    devices  = db.session.query(Device).order_by(Device.name).all()
    history  = db.session.query(SSHCommand).order_by(SSHCommand.executed_at.desc()).limit(20).all()
    return render_template("ssh.html", devices=devices, history=history, active="ssh")


@bp.route("/ssh/run", methods=["POST"])
def run():
    device_ids = request.form.getlist("device_ids")
    command    = request.form.get("command", "").strip()
    username   = request.form.get("username", "").strip()
    password   = request.form.get("password", "").strip()
    ssh_port   = request.form.get("ssh_port", "").strip()

    if not device_ids:
        flash("Sélectionnez au moins un équipement.", "error")
        return redirect(url_for("ssh.index"))

    if not command:
        flash("Écrivez la configuration avant de déployer.", "error")
        return redirect(url_for("ssh.index"))

    results = []
    for device_id in device_ids:
        try:
            device = db.session.get(Device, int(device_id))
        except (ValueError, TypeError):
            continue

        if device is None:
            continue

        device_username = username or device.ssh_user
        device_password = password or device.ssh_password
        device_port = int(ssh_port) if ssh_port else (device.ssh_port or 22)

        output, error = ssh_service.run_command(
            host     = device.ip_address,
            port     = device_port,
            username = device_username,
            password = device_password,
            command  = command,
        )

        status = "failed" if error else "success"
        results.append((device, output, error, status))

        cmd = SSHCommand(
            device_id = device.id,
            command   = command,
            output    = output,
            error     = error,
            status    = status,
        )
        db.session.add(cmd)
        db.session.add(OperationLog(op_type="command", title=f"Déploiement SSH sur {device.name}", status=status))

    if not results:
        flash("Aucun équipement valide trouvé pour le déploiement.", "error")
        return redirect(url_for("ssh.index"))

    db.session.commit()

    successful = sum(1 for _, _, error, _ in results if not error)
    failed = len(results) - successful
    if successful and not failed:
        flash(f"Déploiement terminé sur {successful} équipement(s).", "success")
    elif successful:
        flash(f"Déploiement terminé sur {successful} équipement(s), {failed} échec(s).", "warning")
    else:
        flash("Le déploiement a échoué sur tous les équipements.", "error")

    return redirect(url_for("ssh.index"))