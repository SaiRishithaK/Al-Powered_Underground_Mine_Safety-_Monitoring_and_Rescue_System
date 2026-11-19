"""Simulated mine-environment readings and configurable hazard thresholds."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
import json
import math
from pathlib import Path
import random
from typing import Any


@dataclass(frozen=True)
class Threshold:
    warning: float
    critical: float
    unit: str

    def __post_init__(self) -> None:
        if self.warning < 0 or self.critical <= self.warning:
            raise ValueError("Thresholds must be non-negative and critical > warning.")


DEFAULT_THRESHOLDS = {
    "methane": Threshold(warning=1.0, critical=1.5, unit="% vol (demo)"),
    "carbon_monoxide": Threshold(warning=50.0, critical=100.0, unit="ppm"),
    "temperature": Threshold(warning=35.0, critical=40.0, unit="°C"),
}

SENSOR_JSON_READING_FIELDS = (
    "methane_ppm",
    "carbon_monoxide_ppm",
    "temperature_c",
    "humidity_percent",
)


def load_sensor_records(
    path: Path,
    require_hazard_label: bool = False,
) -> list[dict[str, Any]]:
    """Load and validate the recorded sensor_data.json schema."""
    try:
        with path.open(encoding="utf-8-sig") as sensor_file:
            records = json.load(sensor_file)
    except json.JSONDecodeError as error:
        raise ValueError(
            f"Invalid sensor JSON at line {error.lineno}, column {error.colno}."
        ) from error

    if not isinstance(records, list):
        raise ValueError("Sensor JSON must contain a top-level array of readings.")

    if not records:
        raise ValueError("Sensor JSON must contain at least one reading.")

    previous_timestamp = None
    for index, record in enumerate(records):
        prefix = f"Sensor record {index}"
        if not isinstance(record, dict):
            raise ValueError(f"{prefix} must be a JSON object.")

        timestamp = record.get("timestamp")
        if not isinstance(timestamp, str):
            raise ValueError(f"{prefix} is missing a string timestamp.")
        try:
            parsed_timestamp = datetime.fromisoformat(
                timestamp.replace("Z", "+00:00")
            )
        except ValueError as error:
            raise ValueError(f"{prefix} has an invalid ISO-8601 timestamp.") from error
        if previous_timestamp is not None:
            try:
                if parsed_timestamp < previous_timestamp:
                    raise ValueError(f"{prefix} timestamp is out of order.")
            except TypeError as error:
                raise ValueError("Sensor timestamps must use a consistent timezone.") from error
        previous_timestamp = parsed_timestamp

        if not isinstance(record.get("sensor_source"), str):
            raise ValueError(f"{prefix} is missing a string sensor_source.")
        if require_hazard_label and "hazard_zone" not in record:
            raise ValueError(f"{prefix} is missing the hazard_zone training label.")
        if "hazard_zone" in record and not isinstance(record["hazard_zone"], bool):
            raise ValueError(f"{prefix} hazard_zone must be true or false.")

        position = record.get("position_ned")
        if not isinstance(position, dict):
            raise ValueError(f"{prefix} is missing position_ned.")
        for coordinate in ("north_m", "east_m", "down_m"):
            value = position.get(coordinate)
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                raise ValueError(f"{prefix} position_ned.{coordinate} must be numeric.")
            if not math.isfinite(value):
                raise ValueError(f"{prefix} position_ned.{coordinate} must be finite.")

        readings = record.get("readings")
        if not isinstance(readings, dict):
            raise ValueError(f"{prefix} is missing readings.")
        for reading in SENSOR_JSON_READING_FIELDS:
            value = readings.get(reading)
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                raise ValueError(f"{prefix} readings.{reading} must be numeric.")
            if not math.isfinite(value):
                raise ValueError(f"{prefix} readings.{reading} must be finite.")

    return records


class SensorSimulator:
    """Generate repeatable, synthetic readings for pipeline demonstrations."""

    def __init__(self, seed: int = 42, scenario: str = "normal") -> None:
        if scenario not in {"normal", "hazard-demo"}:
            raise ValueError("scenario must be 'normal' or 'hazard-demo'.")
        self._random = random.Random(seed)
        self._scenario = scenario
        self._sample_index = 0
        self._methane = self._random.uniform(0.1, 0.4)
        self._carbon_monoxide = self._random.uniform(3.0, 15.0)
        self._temperature = self._random.uniform(23.0, 29.0)

    def sample(self, timestamp_seconds: float) -> dict[str, float]:
        """Return one synthetic reading set at the given video-relative time."""
        self._methane = min(0.8, max(0.05, self._methane + self._random.uniform(-0.08, 0.08)))
        self._carbon_monoxide = min(
            35.0, max(0.0, self._carbon_monoxide + self._random.uniform(-3.0, 3.0))
        )
        self._temperature = min(
            33.0, max(18.0, self._temperature + self._random.uniform(-0.5, 0.5))
        )

        values = {
            "timestamp_seconds": round(timestamp_seconds, 3),
            "methane": round(self._methane, 3),
            "carbon_monoxide": round(self._carbon_monoxide, 2),
            "temperature": round(self._temperature, 2),
        }
        if self._scenario == "hazard-demo" and self._sample_index == 2:
            values.update(methane=1.2, carbon_monoxide=60.0, temperature=36.0)

        self._sample_index += 1
        return values


def evaluate_hazards(
    readings: dict[str, float],
    thresholds: dict[str, Threshold] | None = None,
) -> list[dict[str, str | float]]:
    """Return one hazard record per sensor reading that crosses a threshold."""
    active_thresholds = DEFAULT_THRESHOLDS if thresholds is None else thresholds
    hazards: list[dict[str, str | float]] = []
    for sensor_name, threshold in active_thresholds.items():
        value = readings[sensor_name]
        if value >= threshold.critical:
            level, crossed_threshold = "critical", threshold.critical
        elif value >= threshold.warning:
            level, crossed_threshold = "warning", threshold.warning
        else:
            continue
        hazards.append(
            {
                "sensor": sensor_name,
                "value": value,
                "unit": threshold.unit,
                "severity": level,
                "threshold": crossed_threshold,
            }
        )
    return hazards
