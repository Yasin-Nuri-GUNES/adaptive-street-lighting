"""End-to-end checks: scenario in, lamp levels and energy numbers out."""

import unittest
from dataclasses import replace

from adaptive_lighting.config import ControlConfig, SystemConfig
from adaptive_lighting.scenarios import build_scenarios
from adaptive_lighting.sensors import NO_NOISE, REALISTIC_NOISE
from adaptive_lighting.simulation import Simulation

CONFIG = SystemConfig()
SCENARIOS = build_scenarios(CONFIG.road)


def simulate(name, noise=NO_NOISE, config=CONFIG):
    scenario = SCENARIOS[name]
    simulation = Simulation.from_scenario(scenario, config, noise=noise)
    return simulation, list(simulation.run(scenario.duration_s))


class ScenarioTest(unittest.TestCase):
    def test_everybody_always_passes_below_a_lit_lamp(self):
        for name, scenario in SCENARIOS.items():
            with self.subTest(name=name):
                simulation, _ = simulate(name)
                expected = CONFIG.road.lamp_count * len(scenario.actors)
                if name != "geri-donen-yaya":
                    self.assertEqual(simulation.passes.total, expected)
                self.assertEqual(simulation.passes.lit, simulation.passes.total)

    def test_light_is_there_despite_sensor_errors(self):
        for name in SCENARIOS:
            with self.subTest(name=name):
                passes = simulate(name, REALISTIC_NOISE)[0].passes
                self.assertEqual(passes.lit, passes.total)

    def test_lamps_that_react_too_late_are_noticed(self):
        slow = ControlConfig(vehicle_lookahead_s=0, ahead_levels=(), fade_up_s=3)
        passes = simulate("hizli-arac", config=replace(CONFIG, control=slow))[0].passes
        self.assertLess(passes.lit, passes.total)

    def test_adaptive_lighting_saves_energy(self):
        for name in SCENARIOS:
            with self.subTest(name=name):
                self.assertGreater(simulate(name)[0].energy.saving_percent, 20)

    def test_empty_road_saves_everything_but_base_level_and_overhead(self):
        # 10% base level (26/255 after rounding) plus 1 W overhead on a 60 W lamp.
        energy = simulate("bos-yol")[0].energy
        self.assertAlmostEqual(energy.saving_percent, 100 * (1 - 26 / 255 - 1 / 60))

    def test_lamps_return_to_the_base_level_at_the_end(self):
        for name in SCENARIOS:
            with self.subTest(name=name):
                last = simulate(name)[1][-1]
                self.assertEqual(set(last.levels), {CONFIG.control.base_level})

    def test_a_waiting_pedestrian_keeps_the_light(self):
        lamp = CONFIG.road.nearest_lamp(1.4 * 100)
        waiting = [s for s in simulate("duran-yaya")[1] if 103 < s.time_s < 131]
        self.assertTrue(waiting)
        self.assertEqual({s.levels[lamp] for s in waiting}, {1.0})

    def test_a_sensor_outage_lights_the_whole_road_until_it_returns(self):
        snapshots = simulate("sensor-arizasi")[1]
        during = [s for s in snapshots if 32 < s.time_s < 60]
        self.assertTrue(all(s.failsafe and min(s.levels) == 1.0 for s in during))
        after = next(s for s in snapshots if s.time_s > 66)
        self.assertFalse(after.failsafe)
        self.assertLess(min(after.levels), 0.2)

    def test_levels_never_jump(self):
        fade = CONFIG.control
        up, down = 0.05 / fade.fade_up_s, 0.05 / fade.fade_down_s
        snapshots = simulate("yogun-aksam", REALISTIC_NOISE)[1]
        for before, after in zip(snapshots, snapshots[1:]):
            for old, new in zip(before.levels, after.levels):
                self.assertLessEqual(new - old, up + 1e-9)
                self.assertLessEqual(old - new, down + 1e-9)

    def test_lamps_can_be_fully_off_on_an_empty_road(self):
        config = replace(CONFIG, control=ControlConfig(base_level=0.0))
        simulation, snapshots = simulate("tek-yaya", config=config)
        self.assertEqual(snapshots[-1].duties, (0,) * CONFIG.road.lamp_count)
        self.assertEqual(simulation.passes.lit, simulation.passes.total)


if __name__ == "__main__":
    unittest.main()
