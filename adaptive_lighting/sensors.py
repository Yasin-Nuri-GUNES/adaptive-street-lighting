"""Sources of sensor frames. The control unit works with any of them."""

from __future__ import annotations

import json
import random
from dataclasses import dataclass
from pathlib import Path
from typing import IO, Iterable, Protocol

from .detection import ContractError, Detection, SensorFrame
from .world import World


class SensorSource(Protocol):
    """Implement this for the camera or the real sensor to replace the simulation."""

    def read(self, now_s: float) -> SensorFrame | None:
        """The newest frame since the last call, or ``None``. Must not block."""


@dataclass(frozen=True)
class SensorNoise:
    position_sigma_m: float = 0.0
    speed_sigma: float = 0.0  # Relative: 0.1 means about 10% error.
    miss_rate: float = 0.0  # Chance to miss an object in one frame.


NO_NOISE = SensorNoise()
REALISTIC_NOISE = SensorNoise(position_sigma_m=0.8, speed_sigma=0.1, miss_rate=0.1)


class FakeSensor:
    """Watches the simulated world and reports it with optional errors."""

    def __init__(
        self,
        world: World,
        *,
        rate_hz: float = 10.0,
        noise: SensorNoise = NO_NOISE,
        outages_s: Iterable[tuple[float, float]] = (),
        seed: int = 1,
    ) -> None:
        self._world = world
        self._interval_s = 1.0 / rate_hz
        self._outages_s = tuple(outages_s)
        self._random = random.Random(seed)
        self._next_frame_s = 0.0
        self.noise = noise
        self.connected = True

    def working_at(self, now_s: float) -> bool:
        return self.connected and not any(
            start <= now_s < end for start, end in self._outages_s
        )

    def read(self, now_s: float) -> SensorFrame | None:
        if not self.working_at(now_s) or now_s < self._next_frame_s - 1e-9:
            return None
        self._next_frame_s = now_s + self._interval_s
        detections = []
        for item in self._world.objects:
            if self._random.random() < self.noise.miss_rate:
                continue
            velocity = item.velocity_mps
            speed = abs(velocity) * self._random.gauss(1.0, self.noise.speed_sigma)
            detections.append(
                Detection(
                    id=item.id,
                    kind=item.kind,
                    position_m=item.position_m
                    + self._random.gauss(0.0, self.noise.position_sigma_m),
                    direction=(velocity > 0) - (velocity < 0),
                    speed_mps=max(speed, 0.0),
                )
            )
        return SensorFrame(now_s, tuple(detections))


class ReplaySensor:
    """Plays back recorded frames, e.g. the output of the camera team's model.

    Playback starts with the first frame, so the recording may use any clock.
    """

    def __init__(self, frames: Iterable[SensorFrame]) -> None:
        self._frames = tuple(frames)
        self._start_s = self._frames[0].timestamp_s if self._frames else 0.0
        self._next = 0
        self.connected = True

    @property
    def duration_s(self) -> float:
        return self._frames[-1].timestamp_s - self._start_s if self._frames else 0.0

    def read(self, now_s: float) -> SensorFrame | None:
        newest = None
        while (
            self._next < len(self._frames)
            and self._frames[self._next].timestamp_s - self._start_s <= now_s + 1e-6
        ):
            newest = self._frames[self._next]
            self._next += 1
        return newest if self.connected else None


class RecordingSensor:
    """Passes frames through and writes each one to a file as a JSON line."""

    def __init__(self, source: SensorSource, file: IO[str]) -> None:
        self._source = source
        self._file = file

    def read(self, now_s: float) -> SensorFrame | None:
        frame = self._source.read(now_s)
        if frame is not None:
            self._file.write(json.dumps(frame.to_dict()) + "\n")
        return frame


def load_frames(path: Path) -> list[SensorFrame]:
    """Read a JSON Lines recording; errors name the line that is wrong."""
    frames: list[SensorFrame] = []
    with path.open(encoding="utf-8-sig") as file:
        for number, line in enumerate(file, start=1):
            if not line.strip():
                continue
            try:
                frame = SensorFrame.from_dict(json.loads(line))
                if frames and frame.timestamp_s <= frames[-1].timestamp_s:
                    raise ContractError("timestamp_s must increase from frame to frame")
            except ValueError as error:  # Also covers invalid JSON.
                raise ContractError(f"{path.name}, line {number}: {error}") from error
            frames.append(frame)
    if not frames:
        raise ContractError(f"{path.name} contains no frames")
    return frames
