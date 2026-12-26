"""All tunable values of the prototype, grouped by the part that uses them."""

from __future__ import annotations

from dataclasses import dataclass, field


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


@dataclass(frozen=True)
class RoadConfig:
    """A straight road measured from 0 to ``length_m`` with evenly spaced lamps."""

    length_m: float = 300.0
    lamp_spacing_m: float = 25.0

    def __post_init__(self) -> None:
        _require(self.lamp_spacing_m > 0, "lamp_spacing_m must be positive")
        _require(
            self.length_m >= self.lamp_spacing_m,
            "length_m must be at least one lamp spacing",
        )

    @property
    def lamp_count(self) -> int:
        return int(self.length_m // self.lamp_spacing_m)

    @property
    def lamp_positions_m(self) -> tuple[float, ...]:
        """Each lamp stands in the middle of the stretch it lights."""
        return tuple(
            (index + 0.5) * self.lamp_spacing_m for index in range(self.lamp_count)
        )

    def nearest_lamp(self, position_m: float) -> int:
        index = int(position_m // self.lamp_spacing_m)
        return min(max(index, 0), self.lamp_count - 1)

    def contains(self, position_m: float) -> bool:
        return 0.0 <= position_m <= self.length_m


@dataclass(frozen=True)
class ControlConfig:
    """Rules that turn detections into lamp levels (0.0 is off, 1.0 is full)."""

    base_level: float = 0.10
    # Levels of the lamps that follow the fully lit ones, in travel direction.
    ahead_levels: tuple[float, ...] = (0.60, 0.30)
    # Every lamp a vehicle reaches within this time is fully lit.
    vehicle_lookahead_s: float = 4.0
    # Below this speed an object counts as standing and both sides are lit.
    standing_speed_mps: float = 0.2
    # Time a full 0-100% change takes.
    fade_up_s: float = 0.5
    fade_down_s: float = 4.0
    # An object missing from the frames is still assumed to move for this long.
    track_hold_s: float = 1.5
    # Without any new frame for this long the sensor counts as failed.
    failsafe_after_s: float = 1.0
    # Share of the measurement error corrected per frame (1.0 disables smoothing).
    position_gain: float = 0.5
    speed_gain: float = 0.2

    def __post_init__(self) -> None:
        _require(0.0 <= self.base_level <= 1.0, "base_level must be within 0-1")
        _require(
            all(0.0 <= level <= 1.0 for level in self.ahead_levels),
            "ahead_levels must be within 0-1",
        )
        _require(self.vehicle_lookahead_s >= 0, "vehicle_lookahead_s must not be negative")
        _require(self.standing_speed_mps >= 0, "standing_speed_mps must not be negative")
        _require(self.fade_up_s > 0 and self.fade_down_s > 0, "fade times must be positive")
        _require(0.0 < self.position_gain <= 1.0, "position_gain must be within 0-1")
        _require(0.0 < self.speed_gain <= 1.0, "speed_gain must be within 0-1")
        # Otherwise the lamps would dim between losing the tracks and the fail-safe.
        _require(
            0 < self.failsafe_after_s <= self.track_hold_s,
            "failsafe_after_s must be positive and not longer than track_hold_s",
        )


@dataclass(frozen=True)
class EnergyConfig:
    """Assumed electrical values; replace them with the real lamp's data sheet."""

    lamp_power_w: float = 60.0
    # Extra draw of sensor and controller per lamp, charged to the adaptive system only.
    overhead_power_w: float = 1.0

    def __post_init__(self) -> None:
        _require(self.lamp_power_w > 0, "lamp_power_w must be positive")
        _require(self.overhead_power_w >= 0, "overhead_power_w must not be negative")


@dataclass(frozen=True)
class SystemConfig:
    road: RoadConfig = field(default_factory=RoadConfig)
    control: ControlConfig = field(default_factory=ControlConfig)
    energy: EnergyConfig = field(default_factory=EnergyConfig)
