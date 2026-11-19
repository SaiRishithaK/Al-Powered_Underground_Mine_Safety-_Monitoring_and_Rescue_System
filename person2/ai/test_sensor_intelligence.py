import unittest
import copy
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from hazard_model import (
    FEATURES,
    predict_records,
    train_grouped_model,
    temporal_split_index,
    train_temporal_model,
)
from sensor_intelligence import (
    SensorSimulator,
    evaluate_hazards,
    load_sensor_records,
)


class SensorIntelligenceTests(unittest.TestCase):
    def test_normal_simulation_stays_below_demo_thresholds(self):
        simulator = SensorSimulator(seed=7)
        readings = [simulator.sample(index) for index in range(10)]

        self.assertTrue(all(not evaluate_hazards(reading) for reading in readings))

    def test_hazard_demo_emits_warning_records(self):
        simulator = SensorSimulator(seed=7, scenario="hazard-demo")
        simulator.sample(0)
        simulator.sample(1)
        readings = simulator.sample(2)

        hazards = evaluate_hazards(readings)

        self.assertEqual(
            {hazard["sensor"] for hazard in hazards},
            {"methane", "carbon_monoxide", "temperature"},
        )
        self.assertTrue(all(hazard["severity"] == "warning" for hazard in hazards))

    def test_critical_threshold_takes_precedence(self):
        hazards = evaluate_hazards(
            {
                "methane": 1.5,
                "carbon_monoxide": 100,
                "temperature": 40,
            }
        )

        self.assertEqual(len(hazards), 3)
        self.assertTrue(all(hazard["severity"] == "critical" for hazard in hazards))

    def test_loads_sensor_json_schema_without_requiring_training_label(self):
        record = {
            "timestamp": "2026-11-10T17:05:53.339423+00:00",
            "position_ned": {"north_m": 1.0, "east_m": 2.0, "down_m": -0.5},
            "sensor_source": "SIMULATED",
            "readings": {
                "methane_ppm": 260.54,
                "carbon_monoxide_ppm": 1.54,
                "temperature_c": 26.91,
                "humidity_percent": 64.73,
            },
        }
        with TemporaryDirectory() as directory:
            path = Path(directory) / "sensor_data.json"
            path.write_text(json.dumps([record]), encoding="utf-8")

            records = load_sensor_records(path)

        self.assertNotIn("hazard_zone", records[0])
        self.assertEqual(
            set(FEATURES),
            {"methane_ppm", "carbon_monoxide_ppm", "temperature_c", "humidity_percent"},
        )

    def test_temporal_split_holds_out_last_hazard_episode(self):
        records = [
            {"hazard_zone": False},
            {"hazard_zone": True},
            {"hazard_zone": True},
            {"hazard_zone": False},
            {"hazard_zone": False},
            {"hazard_zone": True},
            {"hazard_zone": True},
            {"hazard_zone": False},
        ]
        self.assertEqual(temporal_split_index(records), 5)

    def test_model_predicts_from_sensor_values_not_label(self):
        labels = [False, False, False, True, True, False, False, True, True, False, False, False]
        records = []
        for index, label in enumerate(labels):
            records.append({
                "timestamp": f"2026-11-10T17:05:{index:02d}+00:00",
                "position_ned": {"north_m": 0.0, "east_m": float(index), "down_m": 0.0},
                "sensor_source": "SIMULATED",
                "hazard_zone": label,
                "readings": {
                    "methane_ppm": 4000.0 if label else 300.0,
                    "carbon_monoxide_ppm": 35.0 if label else 2.0,
                    "temperature_c": 31.0 if label else 27.0,
                    "humidity_percent": 72.0 if label else 65.0,
                },
            })

        model_bundle, held_out, _ = train_temporal_model(records)
        changed_labels = copy.deepcopy(records)
        for record in changed_labels:
            record["hazard_zone"] = not record["hazard_zone"]
        predictions_with_changed_labels = predict_records(model_bundle, changed_labels)

        self.assertEqual(len(held_out), 5)
        self.assertEqual(
            [item["predicted_hazard_zone"] for item in predictions_with_changed_labels],
            [item["predicted_hazard_zone"] for item in predict_records(model_bundle, records)],
        )

    def test_grouped_model_holds_out_complete_sensor_runs(self):
        labels = [False, False, False, True, True, False, False, True, True, False, False, False]
        runs = []
        for run_number in range(3):
            records = []
            for index, label in enumerate(labels):
                records.append({
                    "timestamp": f"2026-11-10T17:05:{index:02d}+00:00",
                    "position_ned": {
                        "north_m": 0.0,
                        "east_m": float(index),
                        "down_m": 0.0,
                    },
                    "sensor_source": "SIMULATED",
                    "hazard_zone": label,
                    "readings": {
                        "methane_ppm": 4000.0 if label else 300.0,
                        "carbon_monoxide_ppm": 35.0 if label else 2.0,
                        "temperature_c": 31.0 if label else 27.0,
                        "humidity_percent": 72.0 if label else 65.0,
                    },
                })
            runs.append((f"run-{run_number}", records))

        model_bundle, predictions, evaluation = train_grouped_model(runs)

        self.assertEqual(model_bundle["training_runs"], ["run-0", "run-1", "run-2"])
        self.assertEqual(len(predictions), 36)
        self.assertEqual(evaluation["method"], "leave-one-run-out cross-validation")
        self.assertTrue(all("validation_run" in prediction for prediction in predictions))


if __name__ == "__main__":
    unittest.main()
