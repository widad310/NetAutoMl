"""Supervised ML forecasting of future device anomalies.

The target is: "will this device have a warning/critical/failed operation log
in the next HORIZON_HOURS?".  Features only use events strictly older than the
prediction timestamp, which prevents future-data leakage.
"""

from dataclasses import dataclass
from datetime import datetime, timedelta
from math import cos, pi, sin
from typing import Dict, List, Sequence, Tuple

import numpy as np
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import balanced_accuracy_score

from app.models.device import Device
from app.models.ssh import OperationLog


ADVERSE_STATUSES = {"warning", "critical", "failed"}
HORIZON_HOURS = 1
LOOKBACK_DAYS = 7
MIN_POSITIVES = 2
MIN_NEGATIVES = 8


@dataclass
class Forecast:
    device: Device
    probability: float
    feature_values: Dict[str, float]


def _is_related(device: Device, event: OperationLog) -> bool:
    title = (event.title or "").lower()
    return device.name.lower() in title or bool(device.ip_address and device.ip_address.lower() in title)


def _feature_vector(device: Device, events: Sequence[OperationLog], at: datetime) -> Tuple[List[float], Dict[str, float]]:
    start = at - timedelta(days=LOOKBACK_DAYS)
    prior = [event for event in events if start <= event.created_at < at]
    related = [event for event in prior if _is_related(device, event)]
    adverse = [event for event in related if event.status in ADVERSE_STATUSES]
    successes = [event for event in related if event.status in {"success", "info"}]
    recent_global = sum(
        event.status in ADVERSE_STATUSES and event.created_at >= at - timedelta(hours=24)
        for event in prior
    )
    hours_since_activity = min(
        168.0,
        max(0.0, (at - related[-1].created_at).total_seconds() / 3600) if related else 168.0,
    )
    kind = (device.device_type or "other").lower()
    type_flags = [float(token in kind) for token in ("router", "switch", "firewall", "server", "host")]
    hour_angle = 2 * pi * at.hour / 24
    values = {
        "incidents_7d": float(len(adverse)),
        "successes_7d": float(len(successes)),
        "incidents_global_24h": float(recent_global),
        "hours_since_device_activity": hours_since_activity,
    }
    vector = [
        values["incidents_7d"],
        values["successes_7d"],
        values["incidents_global_24h"],
        values["hours_since_device_activity"],
        *type_flags,
        sin(hour_angle),
        cos(hour_angle),
    ]
    return vector, values


def _has_future_anomaly(device: Device, events: Sequence[OperationLog], at: datetime) -> int:
    end = at + timedelta(hours=HORIZON_HOURS)
    return int(any(
        at <= event.created_at < end
        and event.status in ADVERSE_STATUSES
        and _is_related(device, event)
        for event in events
    ))


def _reference_times(events: Sequence[OperationLog]) -> List[datetime]:
    """Build real past observation instants, without synthetic labels."""
    if len(events) < 2:
        return []
    times = sorted({event.created_at for event in events})
    # Each log instant is an observation immediately before the event. The last
    # 24 h are excluded because their future label is not fully observable yet.
    cutoff = datetime.utcnow() - timedelta(hours=HORIZON_HOURS)
    return [stamp for stamp in times if stamp <= cutoff]


class FuturePredictionMLService:
    model_name = "RandomForestClassifier"

    def train_and_predict(self, devices: Sequence[Device], events: Sequence[OperationLog]) -> dict:
        references = _reference_times(events)
        x: List[List[float]] = []
        y: List[int] = []
        for at in references:
            for device in devices:
                row, _ = _feature_vector(device, events, at)
                x.append(row)
                y.append(_has_future_anomaly(device, events, at))

        positives = sum(y)
        negatives = len(y) - positives
        metadata = {
            "model": self.model_name,
            "learning_type": "supervised_binary_classification",
            "target": f"anomaly_in_next_{HORIZON_HOURS}h",
            "horizon_hours": HORIZON_HOURS,
            "training_samples": len(y),
            "positive_samples": positives,
            "negative_samples": negatives,
            "feature_count": 11,
            "uses_heuristic_score": False,
        }
        if positives < MIN_POSITIVES or negatives < MIN_NEGATIVES:
            return {
                "ready": False,
                "reason": (
                    "Historique ML insuffisant : il faut au moins "
                    f"{MIN_POSITIVES} fenêtres avec anomalie et {MIN_NEGATIVES} sans anomalie."
                ),
                "metadata": metadata,
                "forecasts": [],
            }

        matrix = np.asarray(x, dtype=float)
        labels = np.asarray(y, dtype=int)
        model = RandomForestClassifier(
            n_estimators=300,
            max_depth=8,
            min_samples_leaf=2,
            class_weight="balanced_subsample",
            random_state=42,
            n_jobs=-1,
        )

        # Chronological hold-out: the newest 20% is never used to fit the
        # validation model. The final production model then learns all history.
        training_reference_count = max(1, int(len(references) * 0.8))
        split = training_reference_count * len(devices)
        validation_score = None
        if split < len(labels) and len(set(labels[:split])) == 2 and len(set(labels[split:])) == 2:
            validation_model = RandomForestClassifier(
                n_estimators=200, max_depth=8, min_samples_leaf=2,
                class_weight="balanced_subsample", random_state=42, n_jobs=-1,
            )
            validation_model.fit(matrix[:split], labels[:split])
            validation_score = float(balanced_accuracy_score(labels[split:], validation_model.predict(matrix[split:])))

        model.fit(matrix, labels)
        now = datetime.utcnow()
        forecasts: List[Forecast] = []
        for device in devices:
            row, feature_values = _feature_vector(device, events, now)
            probability = float(model.predict_proba(np.asarray([row], dtype=float))[0, 1])
            forecasts.append(Forecast(device=device, probability=probability, feature_values=feature_values))
        forecasts.sort(key=lambda item: item.probability, reverse=True)
        metadata["validation_balanced_accuracy"] = round(validation_score * 100, 2) if validation_score is not None else None
        metadata["trained_at"] = now.isoformat()
        return {"ready": True, "reason": None, "metadata": metadata, "forecasts": forecasts}


future_prediction_ml_service = FuturePredictionMLService()
