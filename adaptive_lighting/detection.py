"""The data contract between any sensor and the control unit.

Whatever produces the data (simulation, camera model, microwave sensor), the
control unit only ever sees ``SensorFrame`` objects. As JSON one frame is::

    {"timestamp_s": 12.5, "detections": [
        {"id": 7, "kind": "pedestrian", "position_m": 42.0,
         "direction": 1, "speed_mps": 1.4}]}

A sensor sends frames at a steady rate, also while the road is empty. An empty
frame means "nobody is here"; no frame at all means "the sensor is broken".
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from enum import Enum
from typing import Any, Mapping


class ContractError(ValueError):
    """Sensor data does not follow the contract."""


class ObjectKind(str, Enum):
    PEDESTRIAN = "pedestrian"
    VEHICLE = "vehicle"


def _number(data: Mapping[str, Any], key: str) -> float:
    value = data.get(key)
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ContractError(f"{key} must be a number, got {value!r}")
    if not math.isfinite(value):
        raise ContractError(f"{key} must be finite, got {value!r}")
    return float(value)


@dataclass(frozen=True)
class Detection:
    """One object on the road as the sensor sees it."""

    id: int | str  # Stays the same while the object is on the road.
    kind: ObjectKind
    position_m: float  # Distance from the start of the road.
    direction: int  # +1 toward the end of the road, -1 toward its start, 0 standing.
    speed_mps: float  # Never negative; the sign lives in ``direction``.

    @property
    def velocity_mps(self) -> float:
        return self.direction * self.speed_mps

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "kind": self.kind.value,
            "position_m": round(self.position_m, 3),
            "direction": self.direction,
            "speed_mps": round(self.speed_mps, 3),
        }

    @classmethod
    def from_dict(cls, data: Any) -> "Detection":
        if not isinstance(data, Mapping):
            raise ContractError(f"a detection must be an object, got {data!r}")
        object_id = data.get("id")
        if isinstance(object_id, bool) or not isinstance(object_id, (int, str)):
            raise ContractError(f"id must be a whole number or text, got {object_id!r}")
        try:
            kind = ObjectKind(data.get("kind"))
        except ValueError:
            allowed = ", ".join(item.value for item in ObjectKind)
            raise ContractError(
                f"kind must be one of {allowed}, got {data.get('kind')!r}"
            ) from None
        direction = _number(data, "direction")
        if direction not in (-1, 0, 1):
            raise ContractError(f"direction must be -1, 0 or 1, got {direction!r}")
        speed = _number(data, "speed_mps")
        if speed < 0:
            raise ContractError(f"speed_mps must not be negative, got {speed!r}")
        return cls(object_id, kind, _number(data, "position_m"), int(direction), speed)


@dataclass(frozen=True)
class SensorFrame:
    """Everything the sensor sees at one moment."""

    timestamp_s: float
    detections: tuple[Detection, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return {
            "timestamp_s": round(self.timestamp_s, 3),
            "detections": [detection.to_dict() for detection in self.detections],
        }

    @classmethod
    def from_dict(cls, data: Any) -> "SensorFrame":
        if not isinstance(data, Mapping):
            raise ContractError(f"a frame must be an object, got {data!r}")
        items = data.get("detections")
        if not isinstance(items, list):
            raise ContractError("detections must be a list")
        detections = tuple(Detection.from_dict(item) for item in items)
        if len({detection.id for detection in detections}) != len(detections):
            raise ContractError("two detections in one frame share the same id")
        return cls(_number(data, "timestamp_s"), detections)
