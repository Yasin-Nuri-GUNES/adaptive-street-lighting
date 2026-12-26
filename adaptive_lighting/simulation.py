"""Connects sensor, control unit, lamps and energy meter into one running system."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Iterator

from .config import RoadConfig, SystemConfig
from .controller import LightingController
from .energy import EnergyMeter
from .lamps import Dimmer, LampOutput, VirtualLamps, level_to_duty
from .scenarios import Scenario
from .sensors import NO_NOISE, FakeSensor, SensorNoise, SensorSource
from .tracking import Track
from .world import ObjectState, World

STEP_S = 0.05
_LIT_LEVEL = 0.95


@dataclass(frozen=True)
class Snapshot:
    time_s: float
    levels: tuple[float, ...]
    duties: tuple[int, ...]
    tracks: tuple[Track, ...]  # What the control unit believes.
    objects: tuple[ObjectState, ...]  # What is really there.
    failsafe: bool


class PassCounter:
    """Counts how often a lamp was fully lit when somebody passed below it.

    Saving energy is easy with dark lamps; this number shows that the light was
    there when it was needed. It compares with the simulated truth, not with the
    sensor data.
    """

    def __init__(self, road: RoadConfig) -> None:
        self._lamps_m = road.lamp_positions_m
        self._positions: dict[int, float] = {}
        self.total = 0
        self.lit = 0

    def add(self, objects: tuple[ObjectState, ...], levels: tuple[float, ...]) -> None:
        for item in objects:
            before, after = self._positions.get(item.id), item.position_m
            if before is None or before == after:
                continue
            for lamp_m, level in zip(self._lamps_m, levels):
                if before < lamp_m <= after or after <= lamp_m < before:
                    self.total += 1
                    self.lit += level >= _LIT_LEVEL
        self._positions = {item.id: item.position_m for item in objects}


class Simulation:
    """One system in simulated time; call :meth:`step` as fast or slow as you like."""

    def __init__(
        self,
        config: SystemConfig,
        sensor: SensorSource,
        world: World | None = None,
        lamps: LampOutput | None = None,
    ) -> None:
        lamp_count = config.road.lamp_count
        self.config = config
        self.sensor = sensor
        self.world = world or World(config.road)
        self.lamps = lamps or VirtualLamps(lamp_count)
        self.energy = EnergyMeter(lamp_count, config.energy)
        self.passes = PassCounter(config.road)
        self.time_s = 0.0
        self._controller = LightingController(config.road, config.control)
        self._dimmer = Dimmer(lamp_count, config.control)

    @classmethod
    def from_scenario(
        cls,
        scenario: Scenario,
        config: SystemConfig,
        *,
        noise: SensorNoise = NO_NOISE,
        sensor_rate_hz: float = 10.0,
        seed: int = 1,
    ) -> "Simulation":
        world = World(config.road, scenario.actors)
        sensor = FakeSensor(
            world,
            rate_hz=sensor_rate_hz,
            noise=noise,
            outages_s=scenario.outages_s,
            seed=seed,
        )
        return cls(config, sensor, world)

    def step(self, elapsed_s: float = STEP_S) -> Snapshot:
        self.time_s += elapsed_s
        objects = self.world.advance(self.time_s)
        decision = self._controller.update(self.time_s, self.sensor.read(self.time_s))
        levels = self._dimmer.step(decision.levels, elapsed_s)
        duties = tuple(level_to_duty(level) for level in levels)
        self.lamps.write(duties)
        self.energy.add(duties, elapsed_s)
        self.passes.add(objects, levels)
        return Snapshot(
            self.time_s, levels, duties, decision.tracks, objects, decision.failsafe
        )

    def run(self, until_s: float, step_s: float = STEP_S) -> Iterator[Snapshot]:
        # Half a step of tolerance absorbs the rounding error of many small steps.
        while self.time_s < until_s - step_s / 2:
            yield self.step(step_s)
