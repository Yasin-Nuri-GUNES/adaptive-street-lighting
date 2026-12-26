"""The control unit: decides how bright every lamp should be."""

from __future__ import annotations

from dataclasses import dataclass

from .config import ControlConfig, RoadConfig
from .detection import ObjectKind, SensorFrame
from .tracking import Track, Tracker


@dataclass(frozen=True)
class Decision:
    levels: tuple[float, ...]  # Wanted level of every lamp, 0.0-1.0.
    tracks: tuple[Track, ...]  # The objects the decision is based on.
    failsafe: bool  # The sensor is silent, so the whole road is lit.


class LightingController:
    """Pure decision logic: no hardware, no clock and no knowledge of the sensor type."""

    def __init__(self, road: RoadConfig, config: ControlConfig) -> None:
        self._road = road
        self.config = config  # May be replaced while running, e.g. the base level.
        self._tracker = Tracker(config)
        self._last_timestamp_s: float | None = None
        self._last_frame_at_s: float | None = None

    def update(self, now_s: float, frame: SensorFrame | None) -> Decision:
        """``frame`` is the frame that arrived since the last call, if any."""
        if self._last_frame_at_s is None:
            self._last_frame_at_s = now_s
        # A frozen sensor may repeat its last frame forever; that is no sign of life.
        if frame is not None and (
            self._last_timestamp_s is None or frame.timestamp_s > self._last_timestamp_s
        ):
            self._last_timestamp_s = frame.timestamp_s
            self._last_frame_at_s = now_s
        else:
            frame = None

        tracks = tuple(self._tracker.update(now_s, frame))
        failsafe = now_s - self._last_frame_at_s > self.config.failsafe_after_s
        if failsafe:
            levels = (1.0,) * self._road.lamp_count
        else:
            levels = self._levels_for(tracks)
        return Decision(levels, tracks, failsafe)

    def _levels_for(self, tracks: tuple[Track, ...]) -> tuple[float, ...]:
        levels = [self.config.base_level] * self._road.lamp_count
        for track in tracks:
            if not self._road.contains(track.position_m):
                continue
            for lamp, level in self._demand(track):
                if 0 <= lamp < len(levels):
                    # Where several objects share a lamp the brightest demand wins.
                    levels[lamp] = max(levels[lamp], level)
        return tuple(levels)

    def _demand(self, track: Track) -> list[tuple[int, float]]:
        nearest = self._road.nearest_lamp(track.position_m)
        if abs(track.velocity_mps) < self.config.standing_speed_mps:
            directions, last_full = (1, -1), nearest
        else:
            direction = 1 if track.velocity_mps > 0 else -1
            directions = (direction,)
            last_full = nearest
            if track.kind is ObjectKind.VEHICLE:
                last_full = self._last_lamp_in_reach(track, nearest, direction)

        low, high = sorted((nearest, last_full))
        demand = [(lamp, 1.0) for lamp in range(low, high + 1)]
        for direction in directions:
            for offset, level in enumerate(self.config.ahead_levels, start=1):
                demand.append((last_full + direction * offset, level))
        return demand

    def _last_lamp_in_reach(self, track: Track, nearest: int, direction: int) -> int:
        """The farthest lamp the vehicle arrives at within the look-ahead time."""
        reach = abs(track.velocity_mps) * self.config.vehicle_lookahead_s
        lamp = nearest
        while 0 <= lamp + direction < self._road.lamp_count:
            position = self._road.lamp_positions_m[lamp + direction]
            if (position - track.position_m) * direction > reach:
                break
            lamp += direction
        return lamp
