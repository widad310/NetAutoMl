from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, List, Tuple

import numpy as np
from loguru import logger

try:
    from sklearn.ensemble import IsolationForest
except Exception:  # pragma: no cover
    IsolationForest = None

from sqlalchemy.orm import Session

from app.models.device import Device
from app.models.ssh import OperationLog


SENSITIVE_PORTS = [22, 23, 80, 443, 135, 161, 445, 8080, 3389]


@dataclass
class Prediction:
    device_id: int
    name: str
    ip_address: str
    level: str  # warning | critical
    score: float  # 0..100


class AnomalyMLService:
    """Simple anomaly scoring service.

    Note: This project already stores a `Device.risk_score`.
    We enrich it with basic heuristics and (optionally) IsolationForest
    when enough devices exist.
    """

    def _device_to_features(self, d: Device) -> List[float]:
        # Heuristic features. Keep it stable and DB-only.
        # Only current operational state is used. A previously persisted ML
        # score must not feed the next prediction and amplify itself.
        status_map = {"offline": 0.0, "online": 0.3, "alert": 0.8, "critical": 1.0}
        status_val = status_map.get((d.status or "").lower(), 0.0)

        device_type = (d.device_type or "").lower()
        type_map = {
            "router": 0.4,
            "switch": 0.3,
            "firewall": 0.7,
            "server": 0.2,
        }
        type_val = type_map.get(device_type, 0.1)

        # Features vector
        return [
            status_val,
            # Retain a low-weight type feature for clustering, but never use
            # it alone as evidence of an operational incident.
            type_val * 0.1,
        ]

    def predict_and_persist(self, db: Session, top_n: int = 5) -> List[Prediction]:
        devices = db.query(Device).all()
        if not devices:
            return []

        # Build feature matrix
        X = np.array([self._device_to_features(d) for d in devices], dtype=float)

        # Default score reflects current operational state, not device type.
        heuristic_scores = []
        for d in devices:
            score = {"online": 0.0, "offline": 60.0, "alert": 75.0, "warning": 60.0, "critical": 90.0}.get((d.status or "").lower(), 10.0)
            heuristic_scores.append(score)

        anomaly_scores = np.array(heuristic_scores, dtype=float)

        # Optional IsolationForest: only if sklearn exists and enough samples
        if IsolationForest is not None and len(devices) >= 6:
            try:
                model = IsolationForest(
                    n_estimators=200,
                    contamination="auto",
                    random_state=42,
                )
                model.fit(X)
                # model.decision_function: higher -> more normal. We invert.
                raw = model.decision_function(X)
                # Normalize raw to 0..1 where 1 is most anomalous
                raw_min = float(raw.min())
                raw_max = float(raw.max())
                if raw_max - raw_min > 1e-9:
                    norm = (raw - raw_min) / (raw_max - raw_min)
                else:
                    norm = np.zeros_like(raw)
                anomaly_scores = (1.0 - norm) * 100.0
            except Exception as e:
                logger.warning(f"IsolationForest failed, fallback to heuristics: {e}")

        # A statistical outlier is not automatically a network incident.
        # Gate the model score using confirmed current operational state.
        for index, device in enumerate(devices):
            status = (device.status or "").lower()
            if status == "online":
                anomaly_scores[index] = min(anomaly_scores[index], 25.0)
            elif status == "offline":
                anomaly_scores[index] = max(anomaly_scores[index], 60.0)
            elif status in {"alert", "warning"}:
                anomaly_scores[index] = max(anomaly_scores[index], 60.0)
            elif status == "critical":
                anomaly_scores[index] = max(anomaly_scores[index], 90.0)

        # Persist top predictions
        predictions: List[Prediction] = []
        for d, score in zip(devices, anomaly_scores.tolist()):
            level = "critical" if score >= 70.0 else "warning" if score >= 50.0 else "info"
            if level == "info":
                # still keep risk_score updated
                d.risk_score = float(score)
                if (d.status or "").lower() == "online":
                    previous_false_positives = (
                        db.query(OperationLog)
                        .filter(
                            OperationLog.op_type == "ml",
                            OperationLog.status.in_(["warning", "critical"]),
                            OperationLog.title.contains(f": {d.name} ("),
                        )
                        .all()
                    )
                    for previous in previous_false_positives:
                        previous.status = "resolved"
                        if "faux positif" not in previous.title.lower():
                            previous.title = f"{previous.title} [Faux positif résolu]"
                continue

            # Store risk without overwriting the real operational status.
            d.risk_score = float(score)

            # Create operation log
            title = (
                f"{level.upper()}: {d.name} ({d.ip_address}) anomalie ML critique "
                f"(score={int(score)})."
            )
            db.add(
                OperationLog(
                    op_type="ml",
                    title=title,
                    status=level,
                )
            )

            predictions.append(
                Prediction(device_id=d.id, name=d.name, ip_address=d.ip_address, level=level, score=float(score))
            )

        db.commit()

        # Sort by score and trim
        predictions.sort(key=lambda p: p.score, reverse=True)
        return predictions[:top_n]


anomaly_ml_service = AnomalyMLService()

