import json
import unittest

from adaptive_lighting.detection import (
    ContractError,
    Detection,
    ObjectKind,
    SensorFrame,
)

VALID = {
    "id": 7,
    "kind": "pedestrian",
    "position_m": 42.0,
    "direction": 1,
    "speed_mps": 1.4,
}


class DetectionTest(unittest.TestCase):
    def test_survives_a_json_round_trip(self):
        frame = SensorFrame(
            12.5, (Detection("car-1", ObjectKind.VEHICLE, 120.0, -1, 13.9),)
        )
        self.assertEqual(
            SensorFrame.from_dict(json.loads(json.dumps(frame.to_dict()))), frame
        )

    def test_velocity_combines_direction_and_speed(self):
        self.assertEqual(Detection.from_dict({**VALID, "direction": -1}).velocity_mps, -1.4)

    def test_rejects_invalid_fields(self):
        invalid = {
            "id": None,
            "kind": "bicycle",
            "position_m": "42",
            "direction": 2,
            "speed_mps": -1,
        }
        for key, value in invalid.items():
            with self.subTest(key=key), self.assertRaises(ContractError):
                Detection.from_dict({**VALID, key: value})
            missing = {name: item for name, item in VALID.items() if name != key}
            with self.subTest(missing=key), self.assertRaises(ContractError):
                Detection.from_dict(missing)

    def test_rejects_numbers_that_are_not_finite(self):
        with self.assertRaises(ContractError):
            Detection.from_dict({**VALID, "position_m": float("nan")})


class SensorFrameTest(unittest.TestCase):
    def test_an_empty_road_is_a_valid_frame(self):
        frame = SensorFrame.from_dict({"timestamp_s": 1, "detections": []})
        self.assertEqual(frame.detections, ())

    def test_rejects_malformed_frames(self):
        for data in (None, [], {"timestamp_s": 1}, {"detections": []}):
            with self.subTest(data=data), self.assertRaises(ContractError):
                SensorFrame.from_dict(data)

    def test_rejects_duplicate_ids(self):
        with self.assertRaises(ContractError):
            SensorFrame.from_dict({"timestamp_s": 1, "detections": [VALID, VALID]})


if __name__ == "__main__":
    unittest.main()
