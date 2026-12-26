"""From wanted lamp levels to PWM duty values."""

from __future__ import annotations

from typing import Protocol, Sequence

from .config import ControlConfig

PWM_MAX = 255  # 8-bit PWM, as used by analogWrite() on Arduino boards.


def level_to_duty(level: float) -> int:
    return round(min(max(level, 0.0), 1.0) * PWM_MAX)


class Dimmer:
    """Moves each lamp gradually toward its target: quickly up, slowly down."""

    def __init__(self, lamp_count: int, config: ControlConfig) -> None:
        self._up_per_s = 1.0 / config.fade_up_s
        self._down_per_s = 1.0 / config.fade_down_s
        self._levels = [config.base_level] * lamp_count

    @property
    def levels(self) -> tuple[float, ...]:
        return tuple(self._levels)

    def step(self, targets: Sequence[float], elapsed_s: float) -> tuple[float, ...]:
        if len(targets) != len(self._levels):
            raise ValueError(f"expected {len(self._levels)} targets, got {len(targets)}")
        for index, target in enumerate(targets):
            level = self._levels[index]
            if target > level:
                self._levels[index] = min(target, level + self._up_per_s * elapsed_s)
            else:
                self._levels[index] = max(target, level - self._down_per_s * elapsed_s)
        return self.levels


class LampOutput(Protocol):
    """Anything that can show PWM values; the real LED driver implements this too."""

    def write(self, duties: Sequence[int]) -> None:
        """Set every lamp, in road order, to a duty value of 0-255."""


class VirtualLamps:
    """Stand-in for the LED hardware: only remembers what was written."""

    def __init__(self, lamp_count: int) -> None:
        self.duties: tuple[int, ...] = (0,) * lamp_count

    def write(self, duties: Sequence[int]) -> None:
        self.duties = tuple(duties)
