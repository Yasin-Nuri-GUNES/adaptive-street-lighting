import unittest

from adaptive_lighting.config import ControlConfig, EnergyConfig, RoadConfig


class RoadConfigTest(unittest.TestCase):
    def test_lamps_stand_in_the_middle_of_their_stretch(self):
        road = RoadConfig(length_m=100, lamp_spacing_m=25)
        self.assertEqual(road.lamp_positions_m, (12.5, 37.5, 62.5, 87.5))

    def test_nearest_lamp_matches_the_closest_position(self):
        road = RoadConfig()
        for position in (0, 10, 24.9, 25.1, 140, 299, 300):
            closest = min(
                range(road.lamp_count),
                key=lambda index: abs(road.lamp_positions_m[index] - position),
            )
            self.assertEqual(road.nearest_lamp(position), closest)

    def test_rejects_a_road_without_lamps(self):
        with self.assertRaises(ValueError):
            RoadConfig(length_m=10, lamp_spacing_m=25)


class ControlConfigTest(unittest.TestCase):
    def test_rejects_levels_outside_the_range(self):
        with self.assertRaises(ValueError):
            ControlConfig(base_level=1.2)
        with self.assertRaises(ValueError):
            ControlConfig(ahead_levels=(0.6, -0.1))

    def test_failsafe_must_start_before_tracks_are_dropped(self):
        with self.assertRaises(ValueError):
            ControlConfig(track_hold_s=1.0, failsafe_after_s=2.0)


class EnergyConfigTest(unittest.TestCase):
    def test_rejects_a_lamp_without_power(self):
        with self.assertRaises(ValueError):
            EnergyConfig(lamp_power_w=0)


if __name__ == "__main__":
    unittest.main()
