"""Train future methane-threshold classifiers on the Mendeley mine dataset."""
from __future__ import annotations

import argparse
from collections import deque
import csv
from datetime import date
import json
import math
from pathlib import Path
import sys
from typing import Any

import joblib
import numpy as np
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import (
    accuracy_score,
    balanced_accuracy_score,
    confusion_matrix,
    f1_score,
    precision_score,
    precision_recall_curve,
    recall_score,
    roc_auc_score,
)


PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_CSV = (
    PROJECT_ROOT
    / "person2"
    / "data"
    / "raw"
    / "mendeley_methane_v1"
    / "methane_data.csv"
)
DEFAULT_OUTPUT = PROJECT_ROOT / "person2" / "results" / "mendeley_methane"
TIME_COLUMNS = ("year", "month", "day", "hour", "minute", "second")
TARGET_SENSORS = ("MM263", "MM264", "MM256")
WARNING_THRESHOLD_PERCENT = 1.0
HORIZON_SECONDS = 180
SAMPLE_INTERVAL_SECONDS = 10
SOURCE_DOI = "10.17632/yd7vw4c5mk.1"


def _format_dataset_time(value: int) -> str:
    ordinal, seconds_in_day = divmod(value, 86400)
    sample_date = date.fromordinal(ordinal)
    hour, seconds_in_hour = divmod(seconds_in_day, 3600)
    minute, second = divmod(seconds_in_hour, 60)
    return (
        f"{sample_date.isoformat()}T"
        f"{hour:02d}:{minute:02d}:{second:02d}"
    )


def collect_examples(
    csv_path: Path,
    sample_interval_seconds: int = SAMPLE_INTERVAL_SECONDS,
    horizon_seconds: int = HORIZON_SECONDS,
    threshold_percent: float = WARNING_THRESHOLD_PERCENT,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, list[str], dict[str, Any]]:
    """Build sampled sensor rows and labels from measurements in the future window."""
    if sample_interval_seconds < 1:
        raise ValueError("Sample interval must be at least one second.")
    if horizon_seconds < 1:
        raise ValueError("Forecast horizon must be at least one second.")
    if threshold_percent <= 0 or not math.isfinite(threshold_percent):
        raise ValueError("Methane threshold must be a positive finite percentage.")

    capacity = 65536
    features = np.empty((capacity, 0), dtype=np.float32)
    labels = np.empty((capacity, len(TARGET_SENSORS)), dtype=np.uint8)
    sample_times = np.empty(capacity, dtype=np.int64)
    feature_names: list[str] = []
    feature_indices: list[int] = []
    time_indices: list[int] = []
    target_indices: list[int] = []
    queues = [deque() for _ in TARGET_SENSORS]
    pending: deque[tuple[int, np.ndarray]] = deque()
    count = 0
    row_count = 0
    gap_count = 0
    missing_intervals = 0
    discarded_gap_samples = 0
    discarded_end_samples = 0
    previous_time = None
    previous_date = None
    date_ordinal = None
    first_time = None
    last_time = None

    def ensure_capacity(required: int) -> None:
        nonlocal capacity, features, labels, sample_times
        if required <= capacity:
            return
        new_capacity = capacity
        while new_capacity < required:
            new_capacity *= 2
        grown_features = np.empty(
            (new_capacity, len(feature_names)), dtype=np.float32
        )
        grown_features[:count] = features[:count]
        grown_labels = np.empty(
            (new_capacity, len(TARGET_SENSORS)), dtype=np.uint8
        )
        grown_labels[:count] = labels[:count]
        grown_times = np.empty(new_capacity, dtype=np.int64)
        grown_times[:count] = sample_times[:count]
        features, labels, sample_times = grown_features, grown_labels, grown_times
        capacity = new_capacity

    with csv_path.open("r", encoding="utf-8-sig", newline="") as source:
        reader = csv.reader(source)
        try:
            headers = next(reader)
        except StopIteration as error:
            raise ValueError("Dataset CSV is empty.") from error

        if len(headers) != len(set(headers)):
            raise ValueError("Dataset CSV contains duplicate column names.")
        if any(name not in headers for name in TIME_COLUMNS):
            raise ValueError("Dataset CSV is missing one or more timestamp columns.")
        if any(name not in headers for name in TARGET_SENSORS):
            raise ValueError(
                "Dataset CSV must contain MM263, MM264, and MM256 target columns."
            )

        feature_names = [name for name in headers if name not in TIME_COLUMNS]
        feature_indices = [headers.index(name) for name in feature_names]
        time_indices = [headers.index(name) for name in TIME_COLUMNS]
        target_indices = [headers.index(name) for name in TARGET_SENSORS]
        features = np.empty((capacity, len(feature_names)), dtype=np.float32)

        for line_number, row in enumerate(reader, start=2):
            row_count += 1
            if len(row) != len(headers):
                raise ValueError(
                    f"CSV row {line_number} has {len(row)} fields; "
                    f"expected {len(headers)}."
                )
            try:
                year, month, day, hour, minute, second = (
                    int(row[index]) for index in time_indices
                )
                current_date = (year, month, day)
                if current_date != previous_date:
                    date_ordinal = date(year, month, day).toordinal()
                    previous_date = current_date
                current_time = (
                    date_ordinal * 86400 + hour * 3600 + minute * 60 + second
                )
                target_values = [float(row[index]) for index in target_indices]
            except (OverflowError, ValueError) as error:
                raise ValueError(
                    f"Invalid timestamp or target value on CSV row {line_number}."
                ) from error

            if not all(math.isfinite(value) for value in target_values):
                raise ValueError(f"Non-finite methane target on CSV row {line_number}.")

            if previous_time is not None:
                delta = current_time - previous_time
                if delta <= 0:
                    raise ValueError(
                        f"Timestamps are not strictly increasing at CSV row {line_number}."
                    )
                if delta != 1:
                    gap_count += 1
                    missing_intervals += delta - 1
                    discarded_gap_samples += len(pending)
                    pending.clear()
                    for queue in queues:
                        queue.clear()

            if first_time is None:
                first_time = current_time
            last_time = current_time

            for queue, value in zip(queues, target_values):
                while queue and queue[-1][1] <= value:
                    queue.pop()
                queue.append((current_time, value))

            while pending and pending[0][0] + horizon_seconds < current_time:
                pending.popleft()
                discarded_gap_samples += 1

            if pending and pending[0][0] + horizon_seconds == current_time:
                sample_time, sample_features = pending.popleft()
                future_labels = []
                for queue in queues:
                    while queue and queue[0][0] <= sample_time:
                        queue.popleft()
                    if not queue:
                        raise ValueError(
                            "No future methane samples were available for a label."
                        )
                    future_labels.append(
                        int(queue[0][1] >= threshold_percent)
                    )
                ensure_capacity(count + 1)
                features[count] = sample_features
                labels[count] = future_labels
                sample_times[count] = sample_time
                count += 1

            if current_time % sample_interval_seconds == 0:
                try:
                    row_features = np.asarray(
                        [float(row[index]) for index in feature_indices],
                        dtype=np.float32,
                    )
                except ValueError as error:
                    raise ValueError(
                        f"Non-numeric sensor feature on CSV row {line_number}."
                    ) from error
                if not np.isfinite(row_features).all():
                    raise ValueError(
                        f"Non-finite sensor feature on CSV row {line_number}."
                    )
                pending.append((current_time, row_features))

            previous_time = current_time

    discarded_end_samples = len(pending)
    if count == 0:
        raise ValueError("No complete examples could be built from this dataset.")

    stats = {
        "records_read": row_count,
        "timestamp_gaps": gap_count,
        "missing_one_second_intervals": missing_intervals,
        "discarded_examples_at_gaps": discarded_gap_samples,
        "discarded_examples_at_end": discarded_end_samples,
        "first_timestamp": _format_dataset_time(first_time),
        "last_timestamp": _format_dataset_time(last_time),
        "labeled_examples": count,
    }
    return (
        features[:count],
        labels[:count],
        sample_times[:count],
        feature_names,
        stats,
    )


def _metrics(actual: np.ndarray, predicted: np.ndarray, probabilities: np.ndarray) -> dict[str, Any]:
    result = {
        "accuracy": float(accuracy_score(actual, predicted)),
        "balanced_accuracy": float(balanced_accuracy_score(actual, predicted)),
        "precision": float(precision_score(actual, predicted, zero_division=0)),
        "recall": float(recall_score(actual, predicted, zero_division=0)),
        "f1": float(f1_score(actual, predicted, zero_division=0)),
        "confusion_matrix_labels": ["below_threshold", "threshold_reached"],
        "confusion_matrix": confusion_matrix(
            actual, predicted, labels=[0, 1]
        ).tolist(),
    }
    result["roc_auc"] = (
        float(roc_auc_score(actual, probabilities))
        if len(np.unique(actual)) == 2
        else None
    )
    return result


def _select_f1_threshold(actual: np.ndarray, probabilities: np.ndarray) -> float:
    if len(np.unique(actual)) != 2:
        raise ValueError("Threshold calibration requires both validation classes.")
    precision, recall, thresholds = precision_recall_curve(actual, probabilities)
    denominator = precision[:-1] + recall[:-1]
    f1_values = np.divide(
        2 * precision[:-1] * recall[:-1],
        denominator,
        out=np.zeros_like(denominator),
        where=denominator != 0,
    )
    best_f1 = np.max(f1_values)
    best_indices = np.flatnonzero(np.isclose(f1_values, best_f1))
    return float(thresholds[best_indices[-1]])


def train_models(
    csv_path: Path,
    output_dir: Path,
    sample_interval_seconds: int = SAMPLE_INTERVAL_SECONDS,
    horizon_seconds: int = HORIZON_SECONDS,
    threshold_percent: float = WARNING_THRESHOLD_PERCENT,
    test_fraction: float = 0.2,
) -> dict[str, Any]:
    if not 0.05 <= test_fraction <= 0.5:
        raise ValueError("Test fraction must be between 0.05 and 0.5.")

    features, labels, sample_times, feature_names, data_stats = collect_examples(
        csv_path,
        sample_interval_seconds,
        horizon_seconds,
        threshold_percent,
    )
    test_start_index = int(len(sample_times) * (1.0 - test_fraction))
    validation_start_index = int(test_start_index * 0.75)
    if validation_start_index <= 0 or validation_start_index >= test_start_index:
        raise ValueError("Not enough labeled examples for training and calibration.")
    validation_start = int(sample_times[validation_start_index])
    test_start = int(sample_times[test_start_index])
    train_mask = sample_times + horizon_seconds < validation_start
    validation_mask = (
        (sample_times >= validation_start)
        & (sample_times + horizon_seconds < test_start)
    )
    test_mask = sample_times >= test_start
    if not train_mask.any() or not validation_mask.any() or not test_mask.any():
        raise ValueError(
            "Chronological split produced an empty training, calibration, or test set."
        )

    output_dir.mkdir(parents=True, exist_ok=True)
    model_results = {}
    for target_index, sensor_name in enumerate(TARGET_SENSORS):
        train_labels = labels[train_mask, target_index].astype(np.int8)
        validation_labels = labels[validation_mask, target_index].astype(np.int8)
        test_labels = labels[test_mask, target_index].astype(np.int8)
        if len(np.unique(train_labels)) != 2:
            raise ValueError(
                f"Training split for {sensor_name} does not contain both classes."
            )
        if len(np.unique(validation_labels)) != 2:
            raise ValueError(
                f"Calibration split for {sensor_name} does not contain both classes."
            )
        if len(np.unique(test_labels)) != 2:
            raise ValueError(
                f"Test split for {sensor_name} does not contain both classes; "
                "a useful accuracy evaluation cannot be calculated."
            )

        model = RandomForestClassifier(
            n_estimators=100,
            max_depth=8,
            min_samples_leaf=2,
            class_weight="balanced",
            random_state=42,
            n_jobs=-1,
        )
        model.fit(features[train_mask], train_labels)
        positive_index = list(model.classes_).index(1)
        validation_probabilities = model.predict_proba(
            features[validation_mask]
        )[:, positive_index]
        prediction_threshold = _select_f1_threshold(
            validation_labels, validation_probabilities
        )
        probabilities = model.predict_proba(features[test_mask])[:, positive_index]
        predictions = (probabilities >= prediction_threshold).astype(np.int8)
        evaluation = _metrics(test_labels, predictions, probabilities)
        evaluation["decision_threshold"] = prediction_threshold
        evaluation["threshold_selection"] = (
            "maximum F1 on the chronological calibration segment"
        )

        model_bundle = {
            "model": model,
            "algorithm": "RandomForestClassifier",
            "features": feature_names,
            "target_sensor": sensor_name,
            "target_threshold_percent_ch4": threshold_percent,
            "forecast_horizon_seconds": horizon_seconds,
            "input_sample_interval_seconds": sample_interval_seconds,
            "prediction_threshold": prediction_threshold,
            "model_parameters": {
                "n_estimators": 100,
                "max_depth": 8,
                "min_samples_leaf": 2,
                "class_weight": "balanced",
                "random_state": 42,
            },
            "train_samples": int(train_mask.sum()),
            "calibration_samples": int(validation_mask.sum()),
            "test_samples": int(test_mask.sum()),
            "train_start": _format_dataset_time(int(sample_times[train_mask][0])),
            "train_end": _format_dataset_time(int(sample_times[train_mask][-1])),
            "calibration_start": _format_dataset_time(
                int(sample_times[validation_mask][0])
            ),
            "calibration_end": _format_dataset_time(
                int(sample_times[validation_mask][-1])
            ),
            "test_start": _format_dataset_time(test_start),
            "test_end": _format_dataset_time(int(sample_times[test_mask][-1])),
            "evaluation": evaluation,
            "source_dataset": {
                "title": "Methane",
                "doi": SOURCE_DOI,
                "license": "CC BY 4.0",
            },
        }
        model_path = output_dir / f"mendeley_methane_{sensor_name}.joblib"
        joblib.dump(model_bundle, model_path)
        model_results[sensor_name] = {
            "model_file": model_path.name,
            "positive_train_samples": int(train_labels.sum()),
            "positive_calibration_samples": int(validation_labels.sum()),
            "positive_test_samples": int(test_labels.sum()),
            **evaluation,
        }

    report = {
        "dataset": {
            "title": "Methane",
            "doi": SOURCE_DOI,
            "license": "CC BY 4.0",
            "source_file": csv_path.name,
            "source_attribution": (
                "Sikora, Marek; Wróbel, Łukasz (2021), “Methane”, "
                "Mendeley Data, V1, doi: 10.17632/yd7vw4c5mk.1"
            ),
        },
        "task": {
            "type": "future threshold classification",
            "target_sensors": list(TARGET_SENSORS),
            "threshold_percent_ch4": threshold_percent,
            "forecast_horizon_seconds": horizon_seconds,
            "input_sample_interval_seconds": sample_interval_seconds,
            "label_rule": (
                "For each target sensor, positive if any recorded value is at "
                "or above the threshold in the following forecast window."
            ),
            "features": feature_names,
            "label_source": "Derived from future methane readings; not supplied labels.",
        },
        "validation": {
            "method": "chronological train/calibration/test split",
            "test_fraction_requested": test_fraction,
            "calibration_start": _format_dataset_time(validation_start),
            "test_start": _format_dataset_time(test_start),
            "training_examples": int(train_mask.sum()),
            "calibration_examples": int(validation_mask.sum()),
            "test_examples": int(test_mask.sum()),
            "forecast_windows_crossing_split_boundaries_removed": True,
            "calibration_method": "decision threshold maximizing F1",
        },
        "model_parameters": {
            "algorithm": "RandomForestClassifier",
            "n_estimators": 100,
            "max_depth": 8,
            "min_samples_leaf": 2,
            "class_weight": "balanced",
            "random_state": 42,
        },
        "data_quality": data_stats,
        "models": model_results,
        "limitations": [
            "One mine and one collection period; temporal holdout does not prove generalization to other mines.",
            "The model predicts future methane threshold exceedance, not CO, CO2, oxygen, or person detection.",
            "Prototype output is not safety-certified and must not control operational safety decisions.",
        ],
    }
    report_path = output_dir / "training_report.json"
    with report_path.open("w", encoding="utf-8") as report_file:
        json.dump(report, report_file, indent=2)
        report_file.write("\n")
    return report


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--csv", type=Path, default=DEFAULT_CSV)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument(
        "--threshold-percent",
        type=float,
        default=WARNING_THRESHOLD_PERCENT,
        help="Future methane threshold in %%CH4 (default: warning level 1.0).",
    )
    parser.add_argument(
        "--horizon-seconds",
        type=int,
        default=HORIZON_SECONDS,
        help="Forecast horizon in seconds (default: 180).",
    )
    parser.add_argument(
        "--sample-interval-seconds",
        type=int,
        default=SAMPLE_INTERVAL_SECONDS,
        help="Use one input row per N seconds (default: 10).",
    )
    parser.add_argument(
        "--test-fraction",
        type=float,
        default=0.2,
        help="Final chronological fraction reserved for testing (default: 0.2).",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    if not args.csv.is_file():
        print(f"ERROR: Dataset CSV not found: {args.csv.resolve()}", file=sys.stderr)
        return 2
    try:
        report = train_models(
            args.csv,
            args.output_dir,
            args.sample_interval_seconds,
            args.horizon_seconds,
            args.threshold_percent,
            args.test_fraction,
        )
    except (OSError, ValueError) as error:
        print(f"ERROR: Could not train methane forecasting models: {error}", file=sys.stderr)
        return 2

    print(f"Dataset records: {report['data_quality']['records_read']}")
    print(f"Labeled examples: {report['data_quality']['labeled_examples']}")
    print(
        "Task: predict >= "
        f"{report['task']['threshold_percent_ch4']}% CH4 in the next "
        f"{report['task']['forecast_horizon_seconds']} seconds"
    )
    for sensor_name, result in report["models"].items():
        print(
            f"{sensor_name}: accuracy={result['accuracy']:.4f}, "
            f"precision={result['precision']:.4f}, "
            f"recall={result['recall']:.4f}, f1={result['f1']:.4f}"
        )
        print(f"  Model: {args.output_dir / result['model_file']}")
    print(f"Report: {args.output_dir / 'training_report.json'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
