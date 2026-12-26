"""Keeps a steady picture of the objects on the road between sensor frames."""

from __future__ import annotations

from dataclasses import dataclass

from .config import ControlConfig
from .detection import Detection, ObjectKind, SensorFrame


@dataclass
class Track:
    id: int | str
    kind: ObjectKind
    position_m: float
    velocity_mps: float
    last_seen_s: float


class Tracker:
    """Smooths measurement noise and bridges short detection gaps.

    Between frames every object keeps moving at its last known velocity, so a
    missed detection does not switch the lamps off above somebody.
    """

    def __init__(self, config: ControlConfig) -> None:
        self._config = config
        self._tracks: dict[int | str, Track] = {}
        self._time_s: float | None = None

    @property
    def tracks(self) -> list[Track]:
        return list(self._tracks.values())

    def update(self, now_s: float, frame: SensorFrame | None) -> list[Track]:
        elapsed = 0.0 if self._time_s is None else now_s - self._time_s
        self._time_s = now_s
        for track in self._tracks.values():
            track.position_m += track.velocity_mps * elapsed

        if frame is not None:
            for detection in frame.detections:
                self._apply(now_s, detection)

        hold = self._config.track_hold_s
        self._tracks = {
            key: track
            for key, track in self._tracks.items()
            if now_s - track.last_seen_s <= hold
        }
        return self.tracks

    def _apply(self, now_s: float, detection: Detection) -> None:
        velocity = detection.velocity_mps
        track = self._tracks.get(detection.id)
        if track is None:
            self._tracks[detection.id] = Track(
                detection.id, detection.kind, detection.position_m, velocity, now_s
            )
            return

        track.kind = detection.kind
        track.last_seen_s = now_s
        track.position_m += self._config.position_gain * (
            detection.position_m - track.position_m
        )
        if track.velocity_mps * velocity > 0:
            track.velocity_mps += self._config.speed_gain * (velocity - track.velocity_mps)
        else:
            # Stopping, starting and turning around take effect at once.
            track.velocity_mps = velocity
