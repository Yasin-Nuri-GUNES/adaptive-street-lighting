"""The running system behind the live view: one simulation the browser can steer."""

from __future__ import annotations

import math
import threading
from dataclasses import replace
from typing import Any, Mapping, Sequence

from .config import SystemConfig
from .detection import ObjectKind, SensorFrame
from .scenarios import Scenario, build_scenarios
from .sensors import NO_NOISE, REALISTIC_NOISE, FakeSensor, ReplaySensor
from .simulation import STEP_S, Simulation, Snapshot

SPEEDS = (1, 2, 5, 10)
MAX_OBJECTS = 30
_WALK_MPS = 1.4
_TAIL_S = 8.0  # Keeps running until the lamps have dimmed after the last object.
_RECORDING = "kayit"
_MAX_TICK_S = 0.25  # A longer pause (e.g. a sleeping laptop) is not caught up.

FREE_MODE = Scenario(
    "serbest", "Serbest mod", "Yol boş başlar; yayaları ve araçları sen gönderirsin.", math.inf
)


class LiveSession:
    """Thread-safe: the clock thread calls :meth:`tick`, requests call the rest."""

    def __init__(
        self,
        config: SystemConfig,
        recording: Sequence[SensorFrame] = (),
        recording_name: str = "",
    ) -> None:
        """With a recording, the view starts with it; the scenarios stay available."""
        self._lock = threading.Lock()
        self._config = config
        self._recording = recording
        self._scenarios = {FREE_MODE.name: FREE_MODE, **build_scenarios(config.road)}
        self._scenario = self._scenarios["yaya-ve-arac"]
        if recording:
            self._scenario = Scenario(
                _RECORDING,
                f"Kayıt: {recording_name}",
                "Dosyadan okunan sensör verisi. Yoldakiler sensörün gördüğü yerde çizilir.",
                ReplaySensor(recording).duration_s,
            )
            self._scenarios = {_RECORDING: self._scenario, **self._scenarios}
        self._base_level = config.control.base_level
        self._noise = False
        self._speed = 2
        self._run_id = 0
        self._restart()

    def _restart(self) -> None:
        control = replace(self._config.control, base_level=self._base_level)
        config = replace(self._config, control=control)
        if self._replaying:
            self._simulation = Simulation(config, ReplaySensor(self._recording))
        else:
            self._simulation = Simulation.from_scenario(
                self._scenario, config, noise=self._noise_model()
            )
        self._sensor: FakeSensor | ReplaySensor = self._simulation.sensor
        self._paused = False
        self._pending_s = 0.0
        self._last_busy_s = -_TAIL_S
        self._run_id += 1
        self._snapshot: Snapshot = self._simulation.step()

    @property
    def _replaying(self) -> bool:
        return self._scenario.name == _RECORDING

    def _noise_model(self):
        return REALISTIC_NOISE if self._noise else NO_NOISE

    @property
    def _finished(self) -> bool:
        now = self._simulation.time_s
        return now >= self._scenario.duration_s and now >= self._last_busy_s + _TAIL_S

    def tick(self, elapsed_s: float) -> None:
        """Advance by ``elapsed_s`` of real time."""
        with self._lock:
            if self._paused:
                return
            self._pending_s += min(elapsed_s, _MAX_TICK_S) * self._speed
            while self._pending_s >= STEP_S:
                self._pending_s -= STEP_S
                if self._finished:
                    continue
                self._snapshot = self._simulation.step()
                if self._snapshot.objects:
                    self._last_busy_s = self._simulation.time_s

    def setup(self) -> dict[str, Any]:
        """What never changes while the program runs."""
        road, energy = self._config.road, self._config.energy
        return {
            "road_length_m": road.length_m,
            "lamp_positions_m": road.lamp_positions_m,
            "fixed_power_w": energy.lamp_power_w * road.lamp_count,
            "max_power_w": (energy.lamp_power_w + energy.overhead_power_w) * road.lamp_count,
            "speeds": SPEEDS,
            "scenarios": [
                {"name": item.name, "title": item.title, "description": item.description}
                for item in self._scenarios.values()
            ],
        }

    def state(self) -> dict[str, Any]:
        with self._lock:
            snapshot, simulation = self._snapshot, self._simulation
            energy, passes = simulation.energy, simulation.passes
            duration = self._scenario.duration_s
            objects = snapshot.objects
            if self._replaying:  # A recording holds no truth, only what the sensor saw.
                road = self._config.road
                objects = [item for item in snapshot.tracks if road.contains(item.position_m)]
            return {
                "run_id": self._run_id,
                "scenario": self._scenario.name,
                "replaying": self._replaying,
                "time_s": round(snapshot.time_s, 2),
                "duration_s": round(duration, 1) if math.isfinite(duration) else None,
                "speed": self._speed,
                "paused": self._paused,
                "finished": self._finished,
                "noise": self._noise,
                "base_level": self._base_level,
                "sensor_connected": self._sensor.connected,
                "failsafe": snapshot.failsafe,
                "duties": snapshot.duties,
                "objects": [_moving(item) for item in objects],
                "tracks": [_moving(item) for item in snapshot.tracks],
                "adaptive_power_w": round(energy.adaptive_power_w, 1),
                "adaptive_wh": round(energy.adaptive_wh, 3),
                "fixed_wh": round(energy.fixed_wh, 3),
                "saving_percent": round(energy.saving_percent, 1),
                "passes": passes.total,
                "lit_passes": passes.lit,
            }

    def command(self, data: Any) -> None:
        """Apply one command from the browser; raises ``ValueError`` if it is invalid."""
        if not isinstance(data, Mapping):
            raise ValueError("a command must be an object")
        handlers = {
            "scenario": self._set_scenario,
            "restart": lambda data: self._restart(),
            "pause": self._set_paused,
            "speed": self._set_speed,
            "add": self._add,
            "noise": self._set_noise,
            "sensor": self._set_sensor,
            "base_level": self._set_base_level,
        }
        handler = handlers.get(str(data.get("type")))
        if handler is None:
            raise ValueError(f"unknown command {data.get('type')!r}")
        with self._lock:
            handler(data)

    def _set_scenario(self, data: Mapping[str, Any]) -> None:
        scenario = self._scenarios.get(str(data.get("value")))
        if scenario is None:
            raise ValueError(f"unknown scenario {data.get('value')!r}")
        self._scenario = scenario
        self._restart()

    def _set_paused(self, data: Mapping[str, Any]) -> None:
        self._paused = _flag(data)

    def _set_speed(self, data: Mapping[str, Any]) -> None:
        if data.get("value") not in SPEEDS:
            raise ValueError(f"speed must be one of {SPEEDS}")
        self._speed = data["value"]

    def _add(self, data: Mapping[str, Any]) -> None:
        if self._replaying:
            raise ValueError("a recording cannot be changed")
        kind = ObjectKind(data.get("kind"))
        direction = data.get("direction")
        if direction not in (-1, 1):
            raise ValueError("direction must be -1 or 1")
        if self._simulation.world.count >= MAX_OBJECTS:
            raise ValueError("the road is full")
        speed = _WALK_MPS
        if kind is ObjectKind.VEHICLE:
            speed = _number(data, "speed_kmh", 5, 150) / 3.6
        self._simulation.world.add(kind, self._simulation.time_s, direction * speed)
        self._last_busy_s = self._simulation.time_s

    def _set_noise(self, data: Mapping[str, Any]) -> None:
        if self._replaying:
            raise ValueError("a recording cannot be changed")
        self._noise = _flag(data)
        self._sensor.noise = self._noise_model()

    def _set_sensor(self, data: Mapping[str, Any]) -> None:
        self._sensor.connected = _flag(data)

    def _set_base_level(self, data: Mapping[str, Any]) -> None:
        self._base_level = _number(data, "value", 0, 1)
        controller = self._simulation.controller
        controller.config = replace(controller.config, base_level=self._base_level)


def _moving(item) -> dict[str, Any]:
    return {
        "id": item.id,
        "kind": item.kind.value,
        "position_m": round(item.position_m, 2),
        "velocity_mps": round(item.velocity_mps, 2),
    }


def _flag(data: Mapping[str, Any]) -> bool:
    value = data.get("value")
    if not isinstance(value, bool):
        raise ValueError("value must be true or false")
    return value


def _number(data: Mapping[str, Any], key: str, low: float, high: float) -> float:
    value = data.get(key)
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{key} must be a number")
    if not low <= value <= high:
        raise ValueError(f"{key} must be within {low}-{high}")
    return float(value)
