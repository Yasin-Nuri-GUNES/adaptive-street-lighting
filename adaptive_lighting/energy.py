"""Compares the adaptive system with lamps that always run at full power."""

from __future__ import annotations

from typing import Sequence

from .config import EnergyConfig
from .lamps import PWM_MAX


class EnergyMeter:
    """Integrates the electrical power of both systems over time.

    An LED driven by PWM draws power in proportion to its duty value. The
    adaptive side also pays for its own sensors and controllers.
    """

    def __init__(self, lamp_count: int, config: EnergyConfig) -> None:
        self._lamp_power_w = config.lamp_power_w
        self._overhead_w = config.overhead_power_w * lamp_count
        self.fixed_power_w = config.lamp_power_w * lamp_count
        self.adaptive_power_w = 0.0
        self.fixed_wh = 0.0
        self.adaptive_wh = 0.0

    def add(self, duties: Sequence[int], elapsed_s: float) -> None:
        self.adaptive_power_w = (
            sum(duties) / PWM_MAX * self._lamp_power_w + self._overhead_w
        )
        self.adaptive_wh += self.adaptive_power_w * elapsed_s / 3600
        self.fixed_wh += self.fixed_power_w * elapsed_s / 3600

    @property
    def saving_percent(self) -> float:
        """Negative if the overhead costs more than the dimming saves."""
        if self.fixed_wh == 0:
            return 0.0
        return 100 * (1 - self.adaptive_wh / self.fixed_wh)
