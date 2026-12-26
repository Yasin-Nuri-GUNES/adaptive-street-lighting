import io
import tempfile
import unittest
from pathlib import Path

from adaptive_lighting.config import RoadConfig
from adaptive_lighting.detection import ContractError, ObjectKind, SensorFrame
from adaptive_lighting.sensors import (
    REALISTIC_NOISE,
    FakeSensor,
    RecordingSensor,
    ReplaySensor,
    SensorNoise,
    load_frames,
)
from adaptive_lighting.world import World


def world_with_vehicle():
    world = World(RoadConfig())
    world.add(ObjectKind.VEHICLE, 0.0, -10.0)
    return world


def read_all(sensor, world, seconds, dt=0.05):
    frames = []
    for step in range(round(seconds / dt)):
        world.advance(step * dt)
        frame = sensor.read(step * dt)
        if frame is not None:
            frames.append(frame)
    return frames


class FakeSensorTest(unittest.TestCase):
    def test_reports_the_truth_without_noise(self):
        world = world_with_vehicle()
        world.advance(2.0)
        (detection,) = FakeSensor(world).read(2.0).detections
        self.assertEqual(detection.kind, ObjectKind.VEHICLE)
        self.assertEqual(
            (detection.position_m, detection.direction, detection.speed_mps),
            (280.0, -1, 10.0),
        )

    def test_sends_frames_at_its_rate(self):
        world = world_with_vehicle()
        self.assertEqual(len(read_all(FakeSensor(world, rate_hz=10), world, 5)), 50)

    def test_same_seed_gives_the_same_noise(self):
        runs = []
        for _ in range(2):
            world = world_with_vehicle()
            sensor = FakeSensor(world, noise=REALISTIC_NOISE, seed=5)
            runs.append(read_all(sensor, world, 5))
        self.assertEqual(*runs)

    def test_misses_objects_at_the_given_rate(self):
        world = world_with_vehicle()
        sensor = FakeSensor(world, noise=SensorNoise(miss_rate=0.3))
        frames = read_all(sensor, world, 28)
        missed = sum(not frame.detections for frame in frames) / len(frames)
        self.assertAlmostEqual(missed, 0.3, delta=0.08)

    def test_is_silent_during_an_outage_and_when_disconnected(self):
        sensor = FakeSensor(world_with_vehicle(), outages_s=[(1, 2)])
        self.assertIsNotNone(sensor.read(0.5))
        self.assertIsNone(sensor.read(1.5))
        self.assertIsNotNone(sensor.read(2.0))
        sensor.connected = False
        self.assertIsNone(sensor.read(3.0))


class RecordingTest(unittest.TestCase):
    def write(self, text):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        path = Path(folder.name) / "frames.jsonl"
        path.write_text(text, encoding="utf-8")
        return path

    def test_a_recording_replays_identically(self):
        world = world_with_vehicle()
        file = io.StringIO()
        frames = read_all(RecordingSensor(FakeSensor(world), file), world, 3)
        loaded = load_frames(self.write(file.getvalue()))
        self.assertEqual(len(loaded), len(frames))
        self.assertEqual(loaded[7].detections[0].id, frames[7].detections[0].id)

        replay = ReplaySensor(loaded)
        self.assertEqual(read_all(replay, World(RoadConfig()), 3), loaded)

    def test_replay_skips_to_the_newest_frame(self):
        replay = ReplaySensor([SensorFrame(0), SensorFrame(1), SensorFrame(2)])
        self.assertEqual(replay.read(1.5), SensorFrame(1))
        self.assertIsNone(replay.read(1.6))

    def test_a_recording_may_use_any_clock(self):
        start = 1_790_000_000.0
        replay = ReplaySensor([SensorFrame(start), SensorFrame(start + 2)])
        self.assertEqual(replay.duration_s, 2)
        self.assertEqual(replay.read(0.05), SensorFrame(start))
        self.assertEqual(replay.read(2), SensorFrame(start + 2))

    def test_errors_name_the_wrong_line(self):
        good = '{"timestamp_s": 1, "detections": []}\n'
        for text in (good + "not json", good + good, good + '{"timestamp_s": 2}'):
            with self.subTest(text=text):
                with self.assertRaisesRegex(ContractError, "line 2"):
                    load_frames(self.write(text))

    def test_the_example_recording_follows_the_contract(self):
        examples = Path(__file__).parents[1] / "examples"
        self.assertTrue(load_frames(examples / "sensor-sample.jsonl"))

    def test_rejects_an_empty_recording(self):
        with self.assertRaises(ContractError):
            load_frames(self.write("\n"))


if __name__ == "__main__":
    unittest.main()
