"""Run YOLOv8n person detection on a video and save an annotated MP4."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import sys

from sensor_intelligence import (
    DEFAULT_THRESHOLDS,
    SensorSimulator,
    evaluate_hazards,
    load_sensor_records,
)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Detect people (COCO class 0) in a video using YOLOv8n."
    )
    parser.add_argument(
        "--source", type=Path,
        default=Path("person2/videos/mine_worker_sample.mp4"),
        help="Input video path (default: the bundled mine sample).",
    )
    parser.add_argument(
        "--output", type=Path,
        default=Path("person2/results/person_detection_output.mp4"),
        help="Where to save the annotated video.",
    )
    parser.add_argument("--model", default="yolov8n.pt", help="YOLO weights (default: yolov8n.pt).")
    parser.add_argument("--conf", type=float, default=0.25, help="Confidence threshold, 0 to 1.")
    parser.add_argument("--imgsz", type=int, default=640, help="YOLO inference image size.")
    parser.add_argument(
        "--events-output",
        type=Path,
        help="JSON event report path (default: the output video path with a .json extension).",
    )
    parser.add_argument(
        "--sensor-interval",
        type=float,
        default=1.0,
        help="Seconds between simulated sensor readings when --sensor-data is not used.",
    )
    parser.add_argument("--sensor-seed", type=int, default=42, help="Seed for repeatable sensor simulation.")
    parser.add_argument(
        "--sensor-data",
        type=Path,
        help="Replay sensor_data.json records instead of generating simulated readings.",
    )
    parser.add_argument(
        "--training-data",
        type=Path,
        nargs="+",
        help="Independent labeled sensor_data.json files for generalized model training.",
    )
    parser.add_argument(
        "--sensor-only",
        action="store_true",
        help="Create a sensor prediction report without loading OpenCV or YOLO.",
    )
    parser.add_argument(
        "--hazard-model",
        type=Path,
        help="Use an existing hazard model instead of training/evaluating one from labeled data.",
    )
    parser.add_argument(
        "--model-output",
        type=Path,
        default=Path("person2/results/hazard_model.joblib"),
        help="Where to save the model trained for temporal evaluation.",
    )
    parser.add_argument(
        "--sensor-scenario",
        choices=("normal", "hazard-demo"),
        default="normal",
        help="Use safe-range readings, or inject a clearly simulated hazard at the third sample.",
    )
    args = parser.parse_args()
    if not 0.0 <= args.conf <= 1.0:
        parser.error("--conf must be between 0 and 1")
    if args.imgsz < 32:
        parser.error("--imgsz must be at least 32")
    if args.sensor_interval <= 0:
        parser.error("--sensor-interval must be greater than 0")
    if args.sensor_only and args.sensor_data is None and args.training_data is None:
        parser.error("--sensor-only requires --sensor-data or --training-data")
    if args.hazard_model is not None and args.sensor_data is None:
        parser.error("--hazard-model requires --sensor-data")
    if args.hazard_model is not None and args.training_data is not None:
        parser.error("Use --hazard-model for inference or --training-data for training, not both.")
    if args.events_output is None:
        args.events_output = (
            Path("person2/results/sensor_replay_output.json")
            if args.sensor_only
            else args.output.with_suffix(".json")
        )
    return args


def make_event(
    event_number: int,
    event_type: str,
    timestamp_seconds: float,
    source: str,
    severity: str,
    data: dict,
    message: str,
) -> dict:
    return {
        "event_id": f"event-{event_number:06d}",
        "event_type": event_type,
        "timestamp_seconds": round(timestamp_seconds, 3),
        "source": source,
        "severity": severity,
        "message": message,
        "data": data,
    }


def build_sensor_events(
    predictions: list[dict],
    model_name: str,
) -> list[dict]:
    events = []
    start_time = (
        datetime.fromisoformat(predictions[0]["timestamp"].replace("Z", "+00:00"))
        if predictions
        else None
    )
    for prediction in predictions:
        if not prediction["predicted_hazard_zone"]:
            continue
        timestamp_seconds = (
            datetime.fromisoformat(prediction["timestamp"].replace("Z", "+00:00"))
            - start_time
        ).total_seconds()
        events.append(
            make_event(
                len(events) + 1,
                "hazard_detected",
                timestamp_seconds,
                str(prediction["sensor_source"]),
                "warning",
                {
                    "predicted_hazard_zone": True,
                    "hazard_probability": prediction["hazard_probability"],
                    "actual_hazard_zone": prediction["actual_hazard_zone"],
                    "model": model_name,
                    "readings": prediction["readings"],
                },
                "The sensor model predicted a hazard-zone reading.",
            )
            | {
                "timestamp": prediction["timestamp"],
                "position_ned": prediction["position_ned"],
            }
        )
    return events


def resequence_event_ids(events: list[dict]) -> None:
    for event_number, event in enumerate(events, start=1):
        event["event_id"] = f"event-{event_number:06d}"


def build_sensor_report(
    predictions: list[dict],
    sensor_data_file: str,
    model_bundle: dict,
    evaluation: dict | None,
) -> dict:
    model_name = str(model_bundle["algorithm"])
    events = build_sensor_events(predictions, model_name)
    sensor_sources = {
        str(prediction["sensor_source"]).upper() for prediction in predictions
    }
    return {
        "schema_version": "1.0",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "simulation_only": bool(sensor_sources)
        and all("SIMULATED" in source for source in sensor_sources),
        "safety_notice": (
            "Hazard predictions are generated by a model trained on the supplied "
            "sensor data. The data source is simulated; this output is for "
            "demonstration only, not for operational safety decisions."
        ),
        "source_video": None,
        "annotated_video": None,
        "sensor_data_file": sensor_data_file,
        "sensor_scenario": None,
        "hazard_detection_method": model_name,
        "hazard_model": {
            "algorithm": model_name,
            "features": model_bundle["features"],
            "prediction_threshold": model_bundle["prediction_threshold"],
            "training_samples": model_bundle["training_samples"],
            "training_runs": model_bundle.get("training_runs"),
            "training_end_timestamp": model_bundle["training_end_timestamp"],
            "evaluation": evaluation,
        },
        "summary": {
            "frames_processed": 0,
            "frames_with_person_detections": 0,
            "person_detections": 0,
            "sensor_samples": len(predictions),
            "survivor_events": 0,
            "hazard_events": len(events),
            "highest_person_confidence": 0.0,
        },
        "sensor_thresholds": None,
        "sensor_readings": predictions,
        "events": events,
    }


def write_report(report: dict, output_path: Path) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", encoding="utf-8") as event_file:
        json.dump(report, event_file, indent=2)
        event_file.write("\n")


def main() -> int:
    args = parse_args()
    if not args.sensor_only and not args.source.is_file():
        print(f"ERROR: Input video not found: {args.source.resolve()}", file=sys.stderr)
        return 2
    if args.sensor_data is not None and not args.sensor_data.is_file():
        print(f"ERROR: Sensor JSON not found: {args.sensor_data.resolve()}", file=sys.stderr)
        return 2

    if args.training_data is not None:
        missing_paths = [path for path in args.training_data if not path.is_file()]
        if missing_paths:
            print(
                "ERROR: Training sensor JSON not found: "
                + ", ".join(str(path.resolve()) for path in missing_paths),
                file=sys.stderr,
            )
            return 2

    sensor_records = None
    if args.sensor_data is not None:
        try:
            sensor_records = load_sensor_records(args.sensor_data)
        except (OSError, ValueError) as error:
            print(f"ERROR: Could not read sensor JSON: {error}", file=sys.stderr)
            return 2

    model_bundle = None
    sensor_predictions = None
    evaluation = None
    sensor_data_file = None if args.sensor_data is None else args.sensor_data.name
    if args.training_data is not None:
        try:
            from hazard_model import (
                predict_records,
                save_model_bundle,
                train_grouped_model,
            )

            training_runs = [
                (path.name, load_sensor_records(path, require_hazard_label=True))
                for path in args.training_data
            ]
            model_bundle, cross_validation_predictions, evaluation = (
                train_grouped_model(training_runs)
            )
            save_model_bundle(model_bundle, args.model_output)
            if sensor_records is None:
                sensor_predictions = cross_validation_predictions
                sensor_data_file = "cross-validation: " + ", ".join(
                    path.name for path in args.training_data
                )
            else:
                sensor_predictions = predict_records(model_bundle, sensor_records)
                sensor_data_file = args.sensor_data.name
        except (ImportError, OSError, ValueError) as error:
            print(f"ERROR: Could not train generalized hazard model: {error}", file=sys.stderr)
            return 2
    elif sensor_records is not None:
        try:
            from hazard_model import (
                load_model_bundle,
                predict_records,
                save_model_bundle,
                train_temporal_model,
            )

            if args.hazard_model is not None:
                if not args.hazard_model.is_file():
                    print(
                        f"ERROR: Hazard model not found: {args.hazard_model.resolve()}",
                        file=sys.stderr,
                    )
                    return 2
                model_bundle = load_model_bundle(args.hazard_model)
                sensor_predictions = predict_records(model_bundle, sensor_records)
            else:
                model_bundle, sensor_predictions, evaluation = train_temporal_model(
                    sensor_records
                )
                save_model_bundle(model_bundle, args.model_output)
        except (ImportError, OSError, ValueError) as error:
            print(f"ERROR: Could not create hazard predictions: {error}", file=sys.stderr)
            return 2

    if args.sensor_only:
        report = build_sensor_report(
            sensor_predictions,
            sensor_data_file,
            model_bundle,
            evaluation,
        )
        write_report(report, args.events_output)
        print(f"Sensor records processed: {report['summary']['sensor_samples']}")
        print(f"Predicted hazard events: {report['summary']['hazard_events']}")
        if evaluation is not None:
            print(
                f"{evaluation['method']} metrics: "
                f"accuracy={evaluation['accuracy']:.3f}, "
                f"precision={evaluation['precision']:.3f}, "
                f"recall={evaluation['recall']:.3f}, "
                f"F1={evaluation['f1']:.3f}"
            )
            print(f"Training samples: {model_bundle['training_samples']}")
            print(f"Validation samples: {evaluation['test_samples']}")
            print(f"Trained model saved to: {args.model_output.resolve()}")
        elif args.hazard_model is not None:
            print(f"Model loaded from: {args.hazard_model.resolve()}")
        print(f"JSON event report saved to: {args.events_output.resolve()}")
        return 0

    try:
        import cv2
        from ultralytics import YOLO
    except ImportError as error:
        print(
            f"ERROR: Video detection dependency is missing: {error}. "
            "Install person2\\requirements.txt, or use --sensor-only for JSON replay.",
            file=sys.stderr,
        )
        return 5

    args.output.parent.mkdir(parents=True, exist_ok=True)
    print(f"Loading model: {args.model}")
    print("On the first run, Ultralytics may download the YOLO weights (internet required).")
    model = YOLO(args.model)

    cap = cv2.VideoCapture(str(args.source))
    if not cap.isOpened():
        print(f"ERROR: Could not open video: {args.source.resolve()}", file=sys.stderr)
        return 3

    fps = cap.get(cv2.CAP_PROP_FPS)
    fps = fps if fps and fps > 0 else 15.0
    width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    writer = cv2.VideoWriter(
        str(args.output), cv2.VideoWriter_fourcc(*"mp4v"), fps, (width, height)
    )
    if not writer.isOpened():
        cap.release()
        print(f"ERROR: Could not create output video: {args.output.resolve()}", file=sys.stderr)
        return 4

    frame_count = 0
    frames_with_people = 0
    total_person_detections = 0
    best_confidence = 0.0
    sensor_simulator = (
        None
        if sensor_predictions is not None
        else SensorSimulator(args.sensor_seed, args.sensor_scenario)
    )
    sensor_readings = [] if sensor_predictions is None else sensor_predictions
    events = []
    next_sensor_time = 0.0

    try:
        while True:
            ok, frame = cap.read()
            if not ok:
                break

            timestamp_seconds = frame_count / fps
            result = model.predict(
                source=frame,
                classes=[0],  # COCO class 0 = person
                conf=args.conf,
                imgsz=args.imgsz,
                verbose=False,
            )[0]

            boxes = result.boxes
            count = 0 if boxes is None else len(boxes)
            frame_count += 1
            total_person_detections += count
            if count:
                frames_with_people += 1
                confidences = boxes.conf.tolist()
                best_confidence = max(best_confidence, max(confidences))
                detections = [
                    {
                        "class": "person",
                        "confidence": round(float(confidence), 4),
                        "bbox_xyxy": [round(float(value), 2) for value in box],
                    }
                    for box, confidence in zip(boxes.xyxy.tolist(), confidences)
                ]
                events.append(
                    make_event(
                        len(events) + 1,
                        "survivor_detected",
                        timestamp_seconds,
                        "camera",
                        "info",
                        {
                            "subject_type": "potential_survivor",
                            "status": "visual person detection; survival and condition unverified",
                            "detections": detections,
                        },
                        "A person was detected in the video; this does not confirm survivor status.",
                    )
                )

            annotated = result.plot()
            writer.write(annotated)

            if sensor_simulator is not None and timestamp_seconds + 1e-9 >= next_sensor_time:
                reading = sensor_simulator.sample(timestamp_seconds)
                sensor_readings.append(reading)
                for hazard in evaluate_hazards(reading):
                    events.append(
                        make_event(
                            len(events) + 1,
                            "hazard_detected",
                            timestamp_seconds,
                            "simulated_sensor",
                            str(hazard["severity"]),
                            hazard,
                            (
                                f"Simulated {hazard['sensor']} reading crossed its "
                                f"{hazard['severity']} threshold."
                            ),
                        )
                    )
                next_sensor_time += args.sensor_interval

    finally:
        cap.release()
        writer.release()

    if sensor_predictions is not None:
        events.extend(
            build_sensor_events(sensor_predictions, str(model_bundle["algorithm"]))
        )
    resequence_event_ids(events)

    sensor_sources = {
        str(record["sensor_source"]).upper() for record in sensor_readings
    }
    simulation_only = (
        sensor_simulator is not None
        or bool(sensor_sources)
        and all("SIMULATED" in source for source in sensor_sources)
    )

    report = {
        "schema_version": "1.0",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "simulation_only": simulation_only,
        "safety_notice": (
            "Sensor readings are simulated or replayed from the supplied data source, "
            "and person detections do not verify survival. This output is for demonstration "
            "only, not for operational mine-safety decisions."
        ),
        "source_video": args.source.name,
        "annotated_video": args.output.name,
        "sensor_data_file": sensor_data_file,
        "sensor_scenario": args.sensor_scenario if sensor_simulator is not None else None,
        "hazard_detection_method": (
            str(model_bundle["algorithm"])
            if sensor_predictions is not None
            else "simulated readings and demo thresholds"
        ),
        "hazard_model": None if model_bundle is None else {
            "algorithm": model_bundle["algorithm"],
            "features": model_bundle["features"],
            "prediction_threshold": model_bundle["prediction_threshold"],
            "training_samples": model_bundle["training_samples"],
            "training_runs": model_bundle.get("training_runs"),
            "training_end_timestamp": model_bundle["training_end_timestamp"],
            "evaluation": evaluation,
        },
        "summary": {
            "frames_processed": frame_count,
            "frames_with_person_detections": frames_with_people,
            "person_detections": total_person_detections,
            "sensor_samples": len(sensor_readings),
            "survivor_events": sum(event["event_type"] == "survivor_detected" for event in events),
            "hazard_events": sum(event["event_type"] == "hazard_detected" for event in events),
            "highest_person_confidence": round(best_confidence, 4),
        },
        "sensor_thresholds": {
            name: {
                "warning": threshold.warning,
                "critical": threshold.critical,
                "unit": threshold.unit,
            }
            for name, threshold in DEFAULT_THRESHOLDS.items()
        } if sensor_simulator is not None else None,
        "sensor_readings": sensor_readings,
        "events": events,
    }
    write_report(report, args.events_output)

    print("\n--- Detection summary ---")
    print(f"Frames processed: {frame_count}")
    print(f"Frames containing a person detection: {frames_with_people}")
    print(f"Total person detections across frames: {total_person_detections}")
    print(f"Highest confidence: {best_confidence:.3f}")
    print(f"Annotated video saved to: {args.output.resolve()}")
    print(f"JSON event report saved to: {args.events_output.resolve()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
