from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from typing import List
from datetime import datetime, timedelta

from app.core.database import get_db
from app.services.anomaly_ml import anomaly_ml_service
from app.services.future_prediction_ml import future_prediction_ml_service
from app.services.ssh_service import ssh_service
from app.models.ssh import SSHCommandLog
import re
from app.models.device import Device
from app.models.ssh import OperationLog

router = APIRouter()


@router.get("/predictions")
def get_predictions(db: Session = Depends(get_db)):
    """Predict future anomalies using a trained supervised ML classifier only."""
    devices = db.query(Device).all()
    events = db.query(OperationLog).order_by(OperationLog.created_at.asc()).all()
    result = future_prediction_ml_service.train_and_predict(devices, events)
    predictions = []
    for forecast in result["forecasts"]:
        device = forecast.device
        probability = round(forecast.probability * 100, 2)
        level = "imminent" if probability >= 70 else "watch" if probability >= 40 else "stable"
        outcome = "Anomalie probable" if level == "imminent" else "Anomalie possible" if level == "watch" else "Aucune anomalie prévue"
        action = (
            "Inspecter rapidement la console, les interfaces et les journaux de cet équipement."
            if level == "imminent" else
            "Renforcer la collecte et programmer un contrôle préventif."
            if level == "watch" else
            "Maintenir la supervision et continuer à enrichir l'historique ML."
        )
        signals = [
            f"Incidents liés sur 7 jours : {int(forecast.feature_values['incidents_7d'])}",
            f"Opérations réussies liées sur 7 jours : {int(forecast.feature_values['successes_7d'])}",
            f"Incidents globaux sur 24 h : {int(forecast.feature_values['incidents_global_24h'])}",
            f"Heures depuis la dernière activité liée : {forecast.feature_values['hours_since_device_activity']:.1f}",
        ]
        predictions.append({
            "device_id": device.id, "name": device.name, "ip_address": device.ip_address,
            "device_type": device.device_type, "status": device.status,
            "forecast_score": probability, "level": level,
            "confidence": result["metadata"].get("validation_balanced_accuracy"),
            "horizon": "1 heure" if result["metadata"]["horizon_hours"] == 1 else f"{result['metadata']['horizon_hours']} heures", "outcome": outcome,
            "last_seen": device.last_seen, "signals": signals, "maintenance_action": action,
        })

    return {
        "model": {"ready": result["ready"], "reason": result["reason"], **result["metadata"]},
        "summary": {
            "total": len(predictions),
            "imminent": sum(item["level"] == "imminent" for item in predictions),
            "watch": sum(item["level"] == "watch" for item in predictions),
            "stable": sum(item["level"] == "stable" for item in predictions),
            "average_forecast": round(sum(item["forecast_score"] for item in predictions) / len(predictions), 2) if predictions else 0,
        },
        "predictions": predictions,
    }


@router.get("/anomalies")
def get_anomalies(db: Session = Depends(get_db)):
    """Return persisted device risks and anomaly-related operation logs."""
    devices = db.query(Device).order_by(Device.risk_score.desc()).all()
    alerts = (
        db.query(OperationLog)
        .filter(OperationLog.status.in_(["warning", "critical", "failed"]))
        .order_by(OperationLog.created_at.desc())
        .limit(100)
        .all()
    )
    return {
        "summary": {
            "critical": sum((device.status == "critical") or (device.risk_score or 0) >= 70 for device in devices),
            "warning": sum(device.status in {"alert", "warning"} or 50 <= (device.risk_score or 0) < 70 for device in devices),
            "offline": sum(device.status == "offline" for device in devices),
            "total_events": len(alerts),
        },
        "devices": [
            {
                "id": device.id,
                "name": device.name,
                "ip_address": device.ip_address,
                "device_type": device.device_type,
                "status": device.status,
                "risk_score": round(device.risk_score or 0, 2),
                "last_seen": device.last_seen,
            }
            for device in devices
        ],
        "events": [
            {
                "id": event.id,
                "type": event.op_type,
                "title": event.title,
                "severity": event.status,
                "created_at": event.created_at,
            }
            for event in alerts
        ],
    }


@router.get("/anomalies/{event_id}")
def get_anomaly_details(event_id: int, db: Session = Depends(get_db)):
    """Return contextual diagnosis and safe remediation suggestions for an event."""
    event = db.query(OperationLog).filter(OperationLog.id == event_id).first()
    if not event or event.status not in {"warning", "critical", "failed"}:
        raise HTTPException(status_code=404, detail="Anomaly not found")

    title_lower = event.title.lower()
    devices = db.query(Device).all()
    device = next(
        (
            candidate
            for candidate in devices
            if candidate.name.lower() in title_lower
            or (candidate.ip_address and candidate.ip_address in event.title)
        ),
        None,
    )

    diagnosis = "Un événement anormal a été enregistré. Vérifiez les journaux et l'état de l'équipement avant toute modification."
    steps = [
        "Confirmer que l'équipement est démarré et que ses liens GNS3 sont actifs.",
        "Ouvrir la console Telnet et contrôler les messages récents.",
        "Comparer la configuration actuelle avec la dernière configuration fonctionnelle.",
    ]
    commands = ["ping 127.0.0.1"]
    findings = []
    live_checks = []
    diagnostic_status = "historical"

    if event.op_type == "ml" or "anomal" in title_lower:
        diagnosis = "Le score de risque de l'équipement dépasse le seuil attendu ou son état diffère de son comportement habituel."
        steps = [
            "Vérifier la disponibilité et la charge de l'équipement.",
            "Contrôler les interfaces en erreur et les changements récents de configuration.",
            "Relancer l'analyse ML après correction pour confirmer la baisse du score.",
        ]
        commands = ["show ip interface brief", "show interfaces", "show logging"]
    elif event.op_type == "command" or "configuration" in title_lower:
        diagnosis = "Une commande Telnet ou une configuration groupée n'a pas été appliquée correctement."
        steps = [
            "Vérifier que la console Telnet GNS3 est disponible.",
            "Tester une commande de lecture avant de renvoyer la configuration.",
            "Corriger la syntaxe selon le système cible, puis appliquer les commandes une par une.",
        ]
        commands = ["show version", "show running-config", "show logging"]
    elif event.op_type == "scan" or "scan" in title_lower:
        diagnosis = "Le scan réseau a échoué ou n'a pas obtenu la réponse attendue de la cible."
        steps = [
            "Valider l'adresse IP ou le CIDR saisi.",
            "Vérifier que les nœuds GNS3 sont démarrés et reliés.",
            "Tester une adresse unique avant de relancer un scan de sous-réseau.",
        ]
        commands = ["ping <adresse_ip>", "traceroute <adresse_ip>"]
    elif "offline" in title_lower or "inaccessible" in title_lower:
        diagnosis = "L'équipement ne répond plus aux contrôles de disponibilité."
        steps = [
            "Démarrer le nœud dans GNS3 s'il est arrêté.",
            "Vérifier le câblage virtuel et l'état administratif des interfaces.",
            "Contrôler l'adressage IP et la passerelle, puis relancer un ping.",
        ]
        commands = ["show ip interface brief", "show interfaces status", "show ip route"]

    if device and device.device_type.lower() == "host":
        commands = ["show ip", "ping <passerelle>"] if device.name.upper().startswith("PC") else ["ip addr", "ip route", "journalctl -p err -n 30"]

    if device and device.device_type.lower() in {"router", "switch", "firewall"} and device.telnet_port:
        check = ssh_service.run_on_device(device, ["terminal length 0", "show ip interface brief"])
        if check.get("error"):
            findings.append({
                "severity": "warning",
                "title": "Diagnostic direct indisponible",
                "detail": check["error"],
            })
        else:
            diagnostic_status = "live"
            output = check.get("output", "")
            interface_pattern = re.compile(
                r"^\s*(\S+)\s+(\d{1,3}(?:\.\d{1,3}){3}|unassigned)\s+\S+\s+\S+\s+(.+?)\s+(up|down)\s*$",
                re.IGNORECASE,
            )
            interfaces = []
            for line in output.splitlines():
                match = interface_pattern.match(line)
                if match:
                    name, address, status, protocol = match.groups()
                    item = {
                        "interface": name,
                        "ip_address": address,
                        "status": status.strip(),
                        "protocol": protocol.lower(),
                    }
                    if item not in interfaces:
                        interfaces.append(item)
            live_checks = interfaces
            failed_interfaces = [
                item for item in interfaces
                if item["status"].lower() != "up" or item["protocol"] != "up"
            ]
            if failed_interfaces:
                for item in failed_interfaces:
                    findings.append({
                        "severity": "critical" if item["protocol"] == "down" else "warning",
                        "title": f"Interface {item['interface']} non opérationnelle",
                        "detail": f"État physique: {item['status']} · protocole: {item['protocol']} · IP: {item['ip_address']}",
                    })
                diagnosis = f"{len(failed_interfaces)} interface(s) de {device.name} ne sont pas pleinement opérationnelles."
            elif interfaces:
                findings.append({
                    "severity": "info",
                    "title": "Interfaces opérationnelles",
                    "detail": "Toutes les interfaces IPv4 retournées par IOS sont actuellement up/up.",
                })
                if event.op_type == "ml":
                    diagnosis = (
                        "Aucune panne d'interface n'est actuellement confirmée. "
                        "Cette alerte provient du score ML relatif et peut être un faux positif."
                    )

    if device and event.op_type == "command":
        command_log = (
            db.query(SSHCommandLog)
            .filter(SSHCommandLog.device_id == device.id, SSHCommandLog.status == "failed")
            .order_by(SSHCommandLog.executed_at.desc())
            .first()
        )
        if command_log:
            exact_error = command_log.error or command_log.output or "La commande a échoué sans message retourné."
            findings.insert(0, {
                "severity": "critical",
                "title": f"Échec de la commande: {command_log.command}",
                "detail": exact_error,
            })
            diagnosis = exact_error

    return {
        "event": {
            "id": event.id,
            "type": event.op_type,
            "title": event.title,
            "severity": event.status,
            "created_at": event.created_at,
        },
        "device": {
            "id": device.id,
            "name": device.name,
            "ip_address": device.ip_address,
            "device_type": device.device_type,
            "status": device.status,
            "risk_score": round(device.risk_score or 0, 2),
            "telnet_host": device.telnet_host,
            "telnet_port": device.telnet_port,
        } if device else None,
        "diagnosis": diagnosis,
        "diagnostic_status": diagnostic_status,
        "findings": findings,
        "live_checks": live_checks,
        "recommended_steps": steps,
        "verification_commands": commands,
        "safety_note": "Vérifiez les commandes sur un seul équipement avant toute exécution groupée.",
    }


@router.post("/predict-dashboard")
def predict_dashboard(top_n: int = 5, db: Session = Depends(get_db)):
    """Predict anomalies (pannes prévues) and update inventory.

    Returns top devices with level + score.
    """
    if top_n <= 0:
        raise HTTPException(status_code=400, detail="top_n must be > 0")

    predictions = anomaly_ml_service.predict_and_persist(db=db, top_n=top_n)

    return {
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
    }

