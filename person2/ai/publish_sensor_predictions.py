"""Publish Person 2 hazard-model predictions to the Mine Rescue dashboard API."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
import time
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from hazard_model import load_model_bundle, predict_records
from sensor_intelligence import load_sensor_records


PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_MODEL = PROJECT_ROOT / "person2" / "results" / "hazard_model.joblib"
DEFAULT_ENDPOINT = "http://localhost:5000/api/hazard-events"


def publish_prediction(
    endpoint: str,
    model_name: str,
    prediction: dict[str, Any],
) -> None:
    payload = {
        "timestamp": prediction["timestamp"],
        "model": model_name,
        "sensor_source": prediction["sensor_source"],
        "predicted_hazard_zone": prediction["predicted_hazard_zone"],
        "hazard_probability": prediction["hazard_probability"],
        "position_ned": prediction["position_ned"],
        "readings": prediction["readings"],
    }
    request = Request(
        endpoint,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urlopen(request, timeout=10) as response:
            if response.status != 201:
                raise RuntimeError(
                    f"Dashboard returned unexpected HTTP status {response.status}."
                )
            response.read()
    except HTTPError as error:
        detail = error.read().decode("utf-8", errors="replace")
        raise RuntimeError(
            f"Dashboard rejected prediction ({error.code}): {detail}"
        ) from error
    except URLError as error:
        raise RuntimeError(
            f"Could not connect to dashboard API: {error.reason}"
        ) from error


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sensor-data", required=True, type=Path)
    parser.add_argument("--hazard-model", type=Path, default=DEFAULT_MODEL)
    parser.add_argument("--endpoint", default=DEFAULT_ENDPOINT)
    parser.add_argument(
        "--interval-seconds",
        type=float,
        default=0,
        help="Pause between posted records to replay them gradually (default: 0).",
    )
    args = parser.parse_args()
    if args.interval_seconds < 0:
        parser.error("--interval-seconds must be non-negative.")
    return args


def main() -> int:
    args = parse_args()
    if not args.sensor_data.is_file():
        print(f"ERROR: Sensor JSON not found: {args.sensor_data}", file=sys.stderr)
        return 2
    if not args.hazard_model.is_file():
        print(f"ERROR: Hazard model not found: {args.hazard_model}", file=sys.stderr)
        return 2

    try:
        records = load_sensor_records(args.sensor_data)
        bundle = load_model_bundle(args.hazard_model)
        model_name = bundle.get("algorithm")
        if not isinstance(model_name, str):
            raise ValueError("Hazard model artifact is missing its algorithm name.")
        predictions = predict_records(bundle, records)
        for index, prediction in enumerate(predictions, start=1):
            publish_prediction(args.endpoint, model_name, prediction)
            if args.interval_seconds and index < len(predictions):
                time.sleep(args.interval_seconds)
    except (OSError, ValueError, RuntimeError) as error:
        print(f"ERROR: {error}", file=sys.stderr)
        return 1

    hazard_count = sum(
        prediction["predicted_hazard_zone"] for prediction in predictions
    )
    print(f"Sensor records published: {len(predictions)}")
    print(f"Predicted hazard records: {hazard_count}")
    print(f"Model: {model_name} ({args.hazard_model})")
    print(f"Dashboard endpoint: {args.endpoint}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
