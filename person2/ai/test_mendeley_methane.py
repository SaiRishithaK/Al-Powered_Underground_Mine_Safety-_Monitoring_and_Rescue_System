import csv
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
import numpy as np

from train_mendeley_methane import collect_examples, _select_f1_threshold


class MendeleyMethaneTests(unittest.TestCase):
    def _write_csv(self, directory: str, rows: list[tuple[int, float, float, float]]) -> Path:
        path = Path(directory) / "fixture.csv"
        headers = [
            "year", "month", "day", "hour", "minute", "second",
            "MM263", "MM264", "MM256", "AUX",
        ]
        start = date(2020, 1, 1).toordinal() * 86400
        with path.open("w", encoding="utf-8", newline="") as output:
            writer = csv.writer(output)
            writer.writerow(headers)
            for seconds, methane263, methane264, methane256 in rows:
                timestamp = start + seconds
                ordinal, seconds_in_day = divmod(timestamp, 86400)
                sample_date = date.fromordinal(ordinal)
                hour, seconds_in_hour = divmod(seconds_in_day, 3600)
                minute, second = divmod(seconds_in_hour, 60)
                writer.writerow([
                    sample_date.year,
                    sample_date.month,
                    sample_date.day,
                    hour,
                    minute,
                    second,
                    methane263,
                    methane264,
                    methane256,
                    seconds,
                ])
        return path

    def test_labels_use_future_window_not_current_reading(self):
        rows = [
            (index, methane, 0.0, 0.0)
            for index, methane in enumerate([2.0, 0.0, 0.0, 0.0, 0.0])
        ]
        with TemporaryDirectory() as directory:
            path = self._write_csv(directory, rows)
            _, labels, _, _, stats = collect_examples(
                path,
                sample_interval_seconds=1,
                horizon_seconds=2,
                threshold_percent=1.0,
            )

        self.assertEqual(labels[:, 0].tolist(), [0, 0, 0])
        self.assertEqual(stats["labeled_examples"], 3)

    def test_timestamp_gap_drops_incomplete_windows(self):
        rows = [
            (0, 0.0, 0.0, 0.0),
            (1, 0.0, 0.0, 0.0),
            (3, 0.0, 0.0, 0.0),
            (4, 1.0, 0.0, 0.0),
            (5, 0.0, 0.0, 0.0),
        ]
        with TemporaryDirectory() as directory:
            path = self._write_csv(directory, rows)
            _, labels, sample_times, _, stats = collect_examples(
                path,
                sample_interval_seconds=1,
                horizon_seconds=2,
                threshold_percent=1.0,
            )

        expected_start = date(2020, 1, 1).toordinal() * 86400
        self.assertEqual(sample_times.tolist(), [expected_start + 3])
        self.assertEqual(labels[:, 0].tolist(), [1])
        self.assertGreaterEqual(stats["discarded_examples_at_gaps"], 2)

    def test_decision_threshold_is_selected_on_calibration_scores(self):
        actual = np.asarray([0, 0, 1, 1], dtype=np.int8)
        probabilities = np.asarray([0.1, 0.4, 0.35, 0.8])

        threshold = _select_f1_threshold(actual, probabilities)

        self.assertAlmostEqual(threshold, 0.35)


if __name__ == "__main__":
    unittest.main()
