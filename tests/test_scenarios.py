import math
import unittest

from adaptive_lighting.config import RoadConfig
from adaptive_lighting.detection import ObjectKind
from adaptive_lighting.scenarios import NIGHT_TRAFFIC, build_night, build_scenarios
from adaptive_lighting.world import Actor, Leg, World

ROAD = RoadConfig()


def actor(*legs, start=0.0, at=0.0):
    return Actor(1, ObjectKind.PEDESTRIAN, at, start, legs)


class ActorTest(unittest.TestCase):
    def test_walks_waits_and_turns_back(self):
        walker = actor(Leg(2, 10), Leg(0, 5), Leg(-2), at=1)
        self.assertIsNone(walker.state_at(0.5))
        expected = {6: (10, 2), 13: (20, 0), 18: (16, -2)}
        for now, (position, velocity) in expected.items():
            state = walker.state_at(now)
            self.assertEqual((state.position_m, state.velocity_mps), (position, velocity))
        self.assertEqual(walker.leaves_at_s(ROAD), 26)

    def test_an_actor_that_stops_for_good_never_leaves(self):
        self.assertEqual(actor(Leg(2, 10), Leg(0)).leaves_at_s(ROAD), math.inf)


class WorldTest(unittest.TestCase):
    def test_objects_enter_and_leave(self):
        world = World(ROAD, [actor(Leg(30), at=5)])
        self.assertEqual(world.advance(4), ())
        self.assertEqual(len(world.advance(6)), 1)
        self.assertEqual(world.advance(16), ())
        self.assertTrue(world.empty)

    def test_added_objects_enter_from_the_matching_end(self):
        world = World(ROAD, [actor(Leg(1))])
        world.add(ObjectKind.VEHICLE, 0.0, -10)
        positions = {item.id: item.position_m for item in world.advance(1.0)}
        self.assertEqual(positions, {1: 1.0, 2: ROAD.length_m - 10})


class CatalogTest(unittest.TestCase):
    def test_every_scenario_ends_after_everyone_left(self):
        for name, scenario in build_scenarios(ROAD).items():
            with self.subTest(name=name):
                self.assertEqual(scenario.name, name)
                self.assertTrue(math.isfinite(scenario.duration_s))
                world = World(ROAD, scenario.actors)
                world.advance(scenario.duration_s)
                self.assertTrue(world.empty)

    def test_night_is_repeatable_and_matches_the_traffic_table(self):
        night = build_night(ROAD, seed=3)
        self.assertEqual(night, build_night(ROAD, seed=3))
        self.assertNotEqual(night, build_night(ROAD, seed=4))
        self.assertEqual(len(night.actors), sum(map(sum, NIGHT_TRAFFIC)))


if __name__ == "__main__":
    unittest.main()
