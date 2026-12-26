import unittest

from adaptive_lighting.config import EnergyConfig
from adaptive_lighting.energy import EnergyMeter


class EnergyMeterTest(unittest.TestCase):
    def test_compares_one_hour_of_operation(self):
        meter = EnergyMeter(2, EnergyConfig(lamp_power_w=50, overhead_power_w=1))
        for _ in range(3600):
            meter.add([255, 0], 1.0)
        self.assertAlmostEqual(meter.fixed_wh, 100)
        self.assertAlmostEqual(meter.adaptive_wh, 52)
        self.assertAlmostEqual(meter.saving_percent, 48)

    def test_overhead_makes_full_brightness_a_net_loss(self):
        meter = EnergyMeter(1, EnergyConfig(lamp_power_w=50, overhead_power_w=1))
        meter.add([255], 60)
        self.assertAlmostEqual(meter.saving_percent, -2)

    def test_reports_no_saving_before_any_time_passed(self):
        self.assertEqual(EnergyMeter(1, EnergyConfig()).saving_percent, 0)


if __name__ == "__main__":
    unittest.main()
