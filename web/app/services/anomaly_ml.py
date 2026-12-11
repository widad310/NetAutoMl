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

from app.models import Device, OperationLog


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
        # risk_score is already present; we treat it as a feature.
        # status encodes into numeric.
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

        # Normalize risk_score-ish to 0..1
        risk_norm = float(d.risk_score or 0.0) / 100.0
        risk_norm = max(0.0, min(1.0, risk_norm))

        # Features vector
        return [
            risk_norm,
            status_val,
            type_val,
            # slight bias: routers/firewalls historically more relevant
            1.0 if device_type in ("router", "firewall") else 0.0,
        ]

    def predict_and_persist(self, db: Session, top_n: int = 5) -> List[Prediction]:
        devices = db.query(Device).all()
        if not devices:
            return []

        # Build feature matrix
        X = np.array([self._device_to_features(d) for d in devices], dtype=float)

        # Default: heuristic score based on risk_score and status
        heuristic_scores = []
        for d in devices:
            base = float(d.risk_score or 0.0)
            status_boost = {"online": 0.0, "offline": 5.0, "alert": 20.0, "critical": 30.0}.get((d.status or "").lower(), 0.0)
            type_boost = {"router": 5.0, "switch": 0.0, "firewall": 15.0, "server": 0.0}.get((d.device_type or "").lower(), 0.0)
            score = max(0.0, min(100.0, base * 0.7 + status_boost + type_boost))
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

        # Persist top predictions
        predictions: List[Prediction] = []
        for d, score in zip(devices, anomaly_scores.tolist()):
            level = "critical" if score >= 70.0 else "warning" if score >= 50.0 else "info"
            if level == "info":
                # still keep risk_score updated
                d.risk_score = float(score)
                continue

            # Update device inventory
            d.risk_score = float(score)
            d.status = "alert" if level == "warning" else "critical"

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
