import unittest

from adaptive_lighting.config import ControlConfig
from adaptive_lighting.lamps import Dimmer, level_to_duty


class PwmTest(unittest.TestCase):
    def test_maps_levels_to_the_8_bit_range(self):
        self.assertEqual([level_to_duty(x) for x in (0, 0.3, 0.6, 1)], [0, 76, 153, 255])

    def test_clamps_levels_outside_the_range(self):
        self.assertEqual([level_to_duty(x) for x in (-1, 2)], [0, 255])


class DimmerTest(unittest.TestCase):
    def setUp(self):
        self.dimmer = Dimmer(1, ControlConfig(base_level=0, fade_up_s=0.5, fade_down_s=4))

    def run_for(self, target, seconds):
        for _ in range(round(seconds / 0.05)):
            self.dimmer.step([target], 0.05)
        return self.dimmer.levels[0]

    def test_brightens_quickly_and_dims_slowly(self):
        self.assertAlmostEqual(self.run_for(1.0, 0.25), 0.5)
        self.assertAlmostEqual(self.run_for(1.0, 0.25), 1.0)
        self.assertAlmostEqual(self.run_for(0.0, 2.0), 0.5)
        self.assertAlmostEqual(self.run_for(0.0, 2.0), 0.0)

    def test_stops_exactly_at_the_target(self):
        self.assertEqual(self.run_for(0.6, 3.0), 0.6)

    def test_rejects_a_wrong_number_of_targets(self):
        with self.assertRaises(ValueError):
            self.dimmer.step([1.0, 1.0], 0.05)


if __name__ == "__main__":
    unittest.main()
