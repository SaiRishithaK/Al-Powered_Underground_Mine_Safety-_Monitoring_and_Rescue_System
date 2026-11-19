"""Train and run a demo hazard classifier from labeled sensor records."""
from __future__ import annotations

from pathlib import Path
from typing import Any


FEATURES = (
    "methane_ppm",
    "carbon_monoxide_ppm",
    "temperature_c",
    "humidity_percent",
)
PREDICTION_THRESHOLD = 0.5


def _feature_matrix(records: list[dict[str, Any]]) -> list[list[float]]:
    return [
        [float(record["readings"][name]) for name in FEATURES]
        for record in records
    ]


def temporal_split_index(records: list[dict[str, Any]]) -> int:
    """Hold out the final contiguous hazard episode and all later samples."""
    starts = [
        index
        for index, record in enumerate(records)
        if record["hazard_zone"]
        and (index == 0 or not records[index - 1]["hazard_zone"])
    ]
    if len(starts) < 2:
        raise ValueError(
            "At least two separate hazard-zone episodes are required for "
            "a time-based train/test evaluation."
        )

    split_index = starts[-1]
    train_labels = {record["hazard_zone"] for record in records[:split_index]}
    test_labels = {record["hazard_zone"] for record in records[split_index:]}
    if train_labels != {False, True} or test_labels != {False, True}:
        raise ValueError(
            "The final hazard episode does not leave both classes in the "
            "training and test periods."
        )
    return split_index


def _new_classifier() -> Any:
    from sklearn.ensemble import RandomForestClassifier

    return RandomForestClassifier(
        n_estimators=100,
        max_depth=8,
        min_samples_leaf=2,
        class_weight="balanced",
        random_state=42,
        n_jobs=1,
    )


def _evaluation_metrics(
    actual_labels: list[int],
    predicted_labels: list[int],
    method: str,
) -> dict[str, Any]:
    from sklearn.metrics import (
        accuracy_score,
        confusion_matrix,
        f1_score,
        precision_score,
        recall_score,
    )

    return {
        "method": method,
        "accuracy": round(accuracy_score(actual_labels, predicted_labels), 4),
        "precision": round(
            precision_score(actual_labels, predicted_labels, zero_division=0), 4
        ),
        "recall": round(
            recall_score(actual_labels, predicted_labels, zero_division=0), 4
        ),
        "f1": round(f1_score(actual_labels, predicted_labels, zero_division=0), 4),
        "confusion_matrix_labels": ["normal", "hazard"],
        "confusion_matrix": confusion_matrix(
            actual_labels, predicted_labels, labels=[0, 1]
        ).tolist(),
    }


def train_temporal_model(
    records: list[dict[str, Any]],
) -> tuple[dict[str, Any], list[dict[str, Any]], dict[str, Any]]:
    """Train on earlier records and evaluate predictions on a later time window."""
    if not records or any("hazard_zone" not in record for record in records):
        raise ValueError("Training requires sensor records labeled with hazard_zone.")

    split_index = temporal_split_index(records)
    train_records = records[:split_index]
    test_records = records[split_index:]
    train_labels = [int(record["hazard_zone"]) for record in train_records]
    test_labels = [int(record["hazard_zone"]) for record in test_records]

    model = _new_classifier()
    model.fit(_feature_matrix(train_records), train_labels)
    hazard_class_index = list(model.classes_).index(1)
    hazard_probabilities = model.predict_proba(_feature_matrix(test_records))[
        :, hazard_class_index
    ]
    predicted_labels = (
        hazard_probabilities >= PREDICTION_THRESHOLD
    ).astype(int).tolist()

    predictions = _prediction_rows(
        test_records,
        predicted_labels,
        hazard_probabilities,
    )
    evaluation = {
        "method": "temporal holdout; final hazard episode and later records",
        "training_samples": len(train_records),
        "test_samples": len(test_records),
        "test_start_timestamp": test_records[0]["timestamp"],
        **_evaluation_metrics(
            test_labels,
            predicted_labels,
            "temporal holdout; final hazard episode and later records",
        ),
    }
    bundle = {
        "model": model,
        "algorithm": "RandomForestClassifier",
        "features": list(FEATURES),
        "prediction_threshold": PREDICTION_THRESHOLD,
        "training_samples": len(train_records),
        "training_end_timestamp": train_records[-1]["timestamp"],
        "evaluation": evaluation,
    }
    return bundle, predictions, evaluation


def train_grouped_model(
    runs: list[tuple[str, list[dict[str, Any]]]],
) -> tuple[dict[str, Any], list[dict[str, Any]], dict[str, Any]]:
    """Evaluate by holding out complete runs, then fit the final model on all runs."""
    if len(runs) < 3:
        raise ValueError(
            "Generalized training requires at least three independent labeled runs "
            "for leave-one-run-out evaluation."
        )

    for run_name, records in runs:
        if not records or any("hazard_zone" not in record for record in records):
            raise ValueError(
                f"Training run {run_name!r} must contain labeled sensor records."
            )

    all_records = [record for _, records in runs for record in records]
    oof_predictions: list[dict[str, Any]] = []
    actual_labels: list[int] = []
    predicted_labels: list[int] = []
    per_run_metrics = []

    for run_index, (run_name, held_out_records) in enumerate(runs):
        training_records = [
            record
            for other_index, (_, records) in enumerate(runs)
            if other_index != run_index
            for record in records
        ]
        train_labels = [int(record["hazard_zone"]) for record in training_records]
        if set(train_labels) != {0, 1}:
            raise ValueError(
                f"Training without run {run_name!r} leaves only one class. "
                "Each training fold must contain normal and hazard examples."
            )

        model = _new_classifier()
        model.fit(_feature_matrix(training_records), train_labels)
        hazard_class_index = list(model.classes_).index(1)
        probabilities = model.predict_proba(_feature_matrix(held_out_records))[
            :, hazard_class_index
        ]
        fold_predictions = (
            probabilities >= PREDICTION_THRESHOLD
        ).astype(int).tolist()
        rows = _prediction_rows(
            held_out_records,
            fold_predictions,
            probabilities,
        )
        for row in rows:
            row["validation_run"] = run_name
        oof_predictions.extend(rows)
        run_actual_labels = [
            int(record["hazard_zone"]) for record in held_out_records
        ]
        actual_labels.extend(run_actual_labels)
        predicted_labels.extend(fold_predictions)
        per_run_metrics.append({
            "run": run_name,
            "test_samples": len(held_out_records),
            **_evaluation_metrics(
                run_actual_labels,
                fold_predictions,
                "held-out run",
            ),
        })

    evaluation = {
        "method": "leave-one-run-out cross-validation",
        "run_count": len(runs),
        "held_out_runs": [name for name, _ in runs],
        "per_run_metrics": per_run_metrics,
        "training_samples": sum(len(records) for _, records in runs),
        "test_samples": len(oof_predictions),
        **_evaluation_metrics(
            actual_labels,
            predicted_labels,
            "leave-one-run-out cross-validation",
        ),
    }

    final_model = _new_classifier()
    final_model.fit(
        _feature_matrix(all_records),
        [int(record["hazard_zone"]) for record in all_records],
    )
    bundle = {
        "model": final_model,
        "algorithm": "RandomForestClassifier",
        "features": list(FEATURES),
        "prediction_threshold": PREDICTION_THRESHOLD,
        "training_samples": len(all_records),
        "training_runs": [name for name, _ in runs],
        "training_end_timestamp": None,
        "evaluation": evaluation,
    }
    return bundle, oof_predictions, evaluation


def predict_records(
    bundle: dict[str, Any],
    records: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Predict hazard labels using sensor readings only; labels are output for comparison."""
    if bundle.get("features") != list(FEATURES):
        raise ValueError("Hazard model feature schema does not match this sensor reader.")

    model = bundle.get("model")
    if model is None:
        raise ValueError("Hazard model artifact does not contain a model.")

    hazard_class_index = list(model.classes_).index(1)
    hazard_probabilities = model.predict_proba(_feature_matrix(records))[
        :, hazard_class_index
    ]
    predicted_labels = (
        hazard_probabilities >= PREDICTION_THRESHOLD
    ).astype(int).tolist()
    return _prediction_rows(records, predicted_labels, hazard_probabilities)


def _prediction_rows(
    records: list[dict[str, Any]],
    predicted_labels: list[int],
    hazard_probabilities: Any,
) -> list[dict[str, Any]]:
    return [
        {
            "timestamp": record["timestamp"],
            "position_ned": record["position_ned"],
            "sensor_source": record["sensor_source"],
            "readings": record["readings"],
            "predicted_hazard_zone": bool(predicted),
            "hazard_probability": round(float(probability), 6),
            "actual_hazard_zone": record.get("hazard_zone"),
        }
        for record, predicted, probability in zip(
            records, predicted_labels, hazard_probabilities
        )
    ]


def save_model_bundle(bundle: dict[str, Any], path: Path) -> None:
    import joblib

    path.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump(bundle, path)


def load_model_bundle(path: Path) -> dict[str, Any]:
    import joblib

    bundle = joblib.load(path)
    if not isinstance(bundle, dict):
        raise ValueError("Hazard model file has an invalid format.")
    if bundle.get("features") != list(FEATURES) or bundle.get("model") is None:
        raise ValueError("Hazard model file is missing required model metadata.")
    return bundle
