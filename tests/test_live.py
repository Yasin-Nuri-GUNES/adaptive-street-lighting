import json
import unittest

from adaptive_lighting.config import SystemConfig
from adaptive_lighting.detection import Detection, ObjectKind, SensorFrame
from adaptive_lighting.live import MAX_OBJECTS, LiveSession


class LiveSessionTest(unittest.TestCase):
    def setUp(self):
        self.session = LiveSession(SystemConfig())
        self.send("scenario", value="serbest")
        self.send("speed", value=1)

    def send(self, type, **data):
        self.session.command({"type": type, **data})

    def run_for(self, seconds):
        """Seconds of real time, delivered in small ticks like the clock thread does."""
        for _ in range(round(seconds / 0.05)):
            self.session.tick(0.05)
        return self.session.state()

    def test_state_and_setup_can_be_sent_as_json(self):
        for data in (self.session.setup(), self.session.state()):
            json.dumps(data, allow_nan=False)

    def test_every_scenario_can_be_selected(self):
        for scenario in self.session.setup()["scenarios"]:
            self.send("scenario", value=scenario["name"])
            state = self.run_for(1)
            self.assertEqual(state["scenario"], scenario["name"])

    def test_speed_multiplies_time_and_pause_stops_it(self):
        start = self.session.state()["time_s"]
        self.send("speed", value=5)
        running = self.run_for(2)["time_s"]
        self.assertAlmostEqual(running - start, 10, delta=0.2)
        self.send("pause", value=True)
        self.assertEqual(self.run_for(2)["time_s"], running)

    def test_sent_objects_light_their_way(self):
        self.send("add", kind="pedestrian", direction=1)
        self.send("add", kind="vehicle", direction=-1, speed_kmh=50)
        state = self.run_for(1)
        self.assertEqual(len(state["objects"]), 2)
        self.assertEqual((state["duties"][0], state["duties"][-1]), (255, 255))

    def test_cutting_the_sensor_triggers_the_failsafe(self):
        self.send("sensor", value=False)
        state = self.run_for(3)
        self.assertTrue(state["failsafe"])
        self.assertEqual(set(state["duties"]), {255})
        self.send("sensor", value=True)
        self.assertFalse(self.run_for(1)["failsafe"])

    def test_base_level_changes_while_running_and_survives_a_restart(self):
        self.send("base_level", value=0.4)
        self.assertEqual(set(self.run_for(2)["duties"]), {102})
        self.send("restart")
        self.assertEqual(set(self.run_for(1)["duties"]), {102})

    def test_a_scenario_finishes_and_continues_for_a_late_object(self):
        self.send("scenario", value="hizli-arac")
        self.assertTrue(self.run_for(30)["finished"])
        self.send("add", kind="vehicle", direction=1, speed_kmh=100)
        self.assertFalse(self.run_for(1)["finished"])
        state = self.run_for(25)
        self.assertTrue(state["finished"])
        self.assertEqual(set(state["duties"]), {26})

    def test_free_mode_never_finishes(self):
        self.assertFalse(self.run_for(30)["finished"])

    def test_rejects_invalid_commands(self):
        for data in (
            None,
            {"type": "explode"},
            {"type": "scenario", "value": "yok"},
            {"type": "speed", "value": 1000},
            {"type": "pause", "value": "yes"},
            {"type": "add", "kind": "bicycle", "direction": 1},
            {"type": "add", "kind": "pedestrian", "direction": 0},
            {"type": "add", "kind": "vehicle", "direction": 1},
            {"type": "base_level", "value": 2},
        ):
            with self.subTest(data=data), self.assertRaises(ValueError):
                self.session.command(data)

    def test_the_road_cannot_be_flooded(self):
        with self.assertRaises(ValueError):
            for _ in range(MAX_OBJECTS + 1):
                self.send("add", kind="pedestrian", direction=1)


class ReplayTest(unittest.TestCase):
    def setUp(self):
        # Ten seconds of a car at 20 m/s, stamped with the time of day.
        frames = [
            SensorFrame(
                1000 + step / 10,
                (Detection("car-a", ObjectKind.VEHICLE, step * 2.0, 1, 20.0),),
            )
            for step in range(101)
        ]
        self.session = LiveSession(SystemConfig(), frames, "test.jsonl")
        self.session.command({"type": "speed", "value": 1})

    def run_for(self, seconds):
        for _ in range(round(seconds / 0.05)):
            self.session.tick(0.05)
        return self.session.state()

    def test_shows_the_recorded_objects(self):
        state = self.run_for(5)
        self.assertTrue(state["replaying"])
        (car,) = state["objects"]
        self.assertEqual(car["id"], "car-a")
        self.assertAlmostEqual(car["position_m"], 100, delta=3)
        self.assertEqual(state["duties"][5], 255)

    def test_stops_with_the_last_frame_instead_of_a_false_alarm(self):
        state = self.run_for(15)
        self.assertTrue(state["finished"])
        self.assertFalse(state["failsafe"])
        self.assertAlmostEqual(state["time_s"], 10, delta=0.1)

    def test_the_connection_can_be_cut(self):
        self.session.command({"type": "sensor", "value": False})
        self.assertTrue(self.run_for(3)["failsafe"])

    def test_a_recording_cannot_be_changed(self):
        for data in (
            {"type": "add", "kind": "pedestrian", "direction": 1},
            {"type": "noise", "value": True},
        ):
            with self.subTest(data=data), self.assertRaises(ValueError):
                self.session.command(data)

    def test_scenarios_stay_available(self):
        self.session.command({"type": "scenario", "value": "tek-yaya"})
        self.assertFalse(self.run_for(1)["replaying"])


if __name__ == "__main__":
    unittest.main()
