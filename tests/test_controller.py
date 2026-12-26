import unittest

from adaptive_lighting.config import ControlConfig, RoadConfig
from adaptive_lighting.controller import LightingController
from adaptive_lighting.detection import Detection, ObjectKind, SensorFrame

PEDESTRIAN = ObjectKind.PEDESTRIAN
VEHICLE = ObjectKind.VEHICLE


class ControllerTest(unittest.TestCase):
    """Lamps stand at 12.5, 37.5, ... 187.5 m; an idle lamp stays at 10%."""

    def setUp(self):
        self.controller = LightingController(
            RoadConfig(length_m=200, lamp_spacing_m=25), ControlConfig()
        )

    def levels(self, *objects):
        detections = tuple(
            Detection(index, kind, position, direction, speed)
            for index, (kind, position, direction, speed) in enumerate(objects)
        )
        decision = self.controller.update(0.0, SensorFrame(0.0, detections))
        return [round(level * 100) for level in decision.levels]

    def test_empty_road_stays_at_the_base_level(self):
        self.assertEqual(self.levels(), [10] * 8)

    def test_pedestrian_lights_the_nearest_lamp_and_the_way_ahead(self):
        self.assertEqual(
            self.levels((PEDESTRIAN, 60, 1, 1.4)), [10, 10, 100, 60, 30, 10, 10, 10]
        )

    def test_pedestrian_walking_back_lights_the_other_side(self):
        self.assertEqual(
            self.levels((PEDESTRIAN, 110, -1, 1.4)), [10, 10, 30, 60, 100, 10, 10, 10]
        )

    def test_standing_pedestrian_lights_both_sides(self):
        self.assertEqual(
            self.levels((PEDESTRIAN, 110, 0, 0)), [10, 10, 30, 60, 100, 60, 30, 10]
        )

    def test_vehicle_lights_every_lamp_within_four_seconds(self):
        # 15 m/s reaches 60 m ahead of 10 m: the lamps at 12.5, 37.5 and 62.5 m.
        self.assertEqual(
            self.levels((VEHICLE, 10, 1, 15)), [100, 100, 100, 60, 30, 10, 10, 10]
        )

    def test_faster_vehicle_lights_more_lamps(self):
        slow = self.levels((VEHICLE, 190, -1, 8)).count(100)
        self.setUp()
        fast = self.levels((VEHICLE, 190, -1, 25)).count(100)
        self.assertGreater(fast, slow)

    def test_brightest_demand_wins_where_objects_overlap(self):
        self.assertEqual(
            self.levels((PEDESTRIAN, 60, 1, 1.4), (PEDESTRIAN, 110, -1, 1.4)),
            [10, 10, 100, 60, 100, 10, 10, 10],
        )

    def test_lamps_past_the_end_of_the_road_are_ignored(self):
        self.assertEqual(
            self.levels((PEDESTRIAN, 190, 1, 1.4)), [10] * 7 + [100]
        )

    def test_objects_off_the_road_are_ignored(self):
        self.assertEqual(
            self.levels((VEHICLE, 205, 1, 15), (PEDESTRIAN, -3, -1, 1.4)), [10] * 8
        )


class FailsafeTest(unittest.TestCase):
    def setUp(self):
        self.controller = LightingController(RoadConfig(), ControlConfig())

    def test_silent_sensor_lights_the_whole_road(self):
        self.controller.update(0.0, SensorFrame(0.0))
        self.assertFalse(self.controller.update(0.9, None).failsafe)
        decision = self.controller.update(1.1, None)
        self.assertTrue(decision.failsafe)
        self.assertEqual(set(decision.levels), {1.0})

    def test_empty_frames_do_not_trigger_the_failsafe(self):
        for step in range(100):
            decision = self.controller.update(step * 0.1, SensorFrame(step * 0.1))
        self.assertFalse(decision.failsafe)

    def test_frozen_sensor_repeating_one_frame_triggers_the_failsafe(self):
        for step in range(20):
            decision = self.controller.update(step * 0.1, SensorFrame(0.0))
        self.assertTrue(decision.failsafe)

    def test_returns_to_normal_once_frames_arrive_again(self):
        self.controller.update(0.0, SensorFrame(0.0))
        self.controller.update(5.0, None)
        self.assertFalse(self.controller.update(5.1, SensorFrame(5.1)).failsafe)

    def test_sensor_that_never_starts_triggers_the_failsafe(self):
        self.controller.update(0.0, None)
        self.assertTrue(self.controller.update(1.5, None).failsafe)


if __name__ == "__main__":
    unittest.main()
