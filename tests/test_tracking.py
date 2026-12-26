import unittest

from adaptive_lighting.config import ControlConfig
from adaptive_lighting.detection import Detection, ObjectKind, SensorFrame
from adaptive_lighting.tracking import Tracker


def frame(now, position, direction=1, speed=2.0):
    return SensorFrame(
        now, (Detection(1, ObjectKind.PEDESTRIAN, position, direction, speed),)
    )


class TrackerTest(unittest.TestCase):
    def setUp(self):
        self.tracker = Tracker(ControlConfig(track_hold_s=1.5))

    def test_follows_clean_measurements_exactly(self):
        for step in range(50):
            now = step * 0.1
            (track,) = self.tracker.update(now, frame(now, 10 + 2 * now))
            self.assertAlmostEqual(track.position_m, 10 + 2 * now)

    def test_keeps_moving_through_a_short_gap(self):
        self.tracker.update(0.0, frame(0.0, 10))
        (track,) = self.tracker.update(1.0, SensorFrame(1.0))
        self.assertAlmostEqual(track.position_m, 12)

    def test_drops_an_object_that_stays_missing(self):
        self.tracker.update(0.0, frame(0.0, 10))
        self.assertEqual(self.tracker.update(1.6, SensorFrame(1.6)), [])

    def test_smooths_a_position_outlier(self):
        self.tracker.update(0.0, frame(0.0, 10))
        (track,) = self.tracker.update(0.1, frame(0.1, 14.2))
        self.assertAlmostEqual(track.position_m, 12.2)

    def test_turning_and_stopping_take_effect_at_once(self):
        self.tracker.update(0.0, frame(0.0, 10))
        (track,) = self.tracker.update(0.1, frame(0.1, 10.2, direction=-1))
        self.assertEqual(track.velocity_mps, -2.0)
        (track,) = self.tracker.update(0.2, frame(0.2, 10.0, direction=0, speed=0))
        self.assertEqual(track.velocity_mps, 0.0)


if __name__ == "__main__":
    unittest.main()
