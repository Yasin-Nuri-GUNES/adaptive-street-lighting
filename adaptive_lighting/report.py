"""Energy report: fixed against adaptive lighting, as an HTML page and a CSV file."""

from __future__ import annotations

import csv
from dataclasses import dataclass, replace
from html import escape
from pathlib import Path
from typing import Callable, Iterable

from .config import SystemConfig
from .detection import ObjectKind
from .scenarios import NIGHT_START_HOUR, Scenario, build_night, build_scenarios
from .simulation import Simulation

_BASE_LEVELS = (0.0, 0.1, 0.2, 0.3)
# A whole night runs in coarser steps; the result differs by less than 0.1 points.
_NIGHT_STEP_S = 0.2
_NIGHT_SENSOR_HZ = 5.0


@dataclass(frozen=True)
class Result:
    title: str
    duration_s: float
    fixed_wh: float
    adaptive_wh: float
    saving_percent: float
    passes: int
    lit_passes: int


@dataclass(frozen=True)
class Hour:
    label: str
    pedestrians: int
    vehicles: int
    adaptive_w: float


@dataclass(frozen=True)
class Report:
    config: SystemConfig
    night: Result
    hours: tuple[Hour, ...]
    scenarios: tuple[Result, ...]
    base_levels: tuple[tuple[float, Result], ...]


def collect(
    config: SystemConfig,
    night: Scenario | None = None,
    progress: Callable[[str], None] = lambda text: None,
) -> Report:
    """Run every scenario and the night, the latter once per base level."""
    scenarios = []
    for scenario in build_scenarios(config.road).values():
        progress(scenario.title)
        simulation = Simulation.from_scenario(scenario, config)
        for _ in simulation.run(scenario.duration_s):
            pass
        scenarios.append(_result(scenario, simulation))

    night = night or build_night(config.road)
    own_level = config.control.base_level
    levels = []
    for level in sorted({*_BASE_LEVELS, own_level}):
        progress(f"{night.title}, taban parlaklık %{_tr(level * 100)}")
        control = replace(config.control, base_level=level)
        result, hours = _run_night(night, replace(config, control=control))
        levels.append((level, result))
        if level == own_level:
            own_result, own_hours = result, hours
    return Report(config, own_result, own_hours, tuple(scenarios), tuple(levels))


def _run_night(night: Scenario, config: SystemConfig) -> tuple[Result, tuple[Hour, ...]]:
    simulation = Simulation.from_scenario(night, config, sensor_rate_hz=_NIGHT_SENSOR_HZ)
    hours = []
    for index in range(round(night.duration_s / 3600)):
        before_wh = simulation.energy.adaptive_wh
        for _ in simulation.run((index + 1) * 3600.0, _NIGHT_STEP_S):
            pass
        kinds = [
            actor.kind for actor in night.actors if actor.enter_at_s // 3600 == index
        ]
        start = (NIGHT_START_HOUR + index) % 24
        hours.append(
            Hour(
                f"{start:02}.00",
                kinds.count(ObjectKind.PEDESTRIAN),
                kinds.count(ObjectKind.VEHICLE),
                simulation.energy.adaptive_wh - before_wh,  # Wh in one hour equal W.
            )
        )
    return _result(night, simulation), tuple(hours)


def _result(scenario: Scenario, simulation: Simulation) -> Result:
    energy, passes = simulation.energy, simulation.passes
    return Result(
        scenario.title,
        scenario.duration_s,
        energy.fixed_wh,
        energy.adaptive_wh,
        energy.saving_percent,
        passes.total,
        passes.lit,
    )


def _tr(value: float, digits: int = 0) -> str:
    """Turkish number format: 1.234,5"""
    return f"{value:,.{digits}f}".translate(str.maketrans(",.", ".,"))


def write_csv(report: Report, path: Path) -> None:
    """Semicolons, decimal commas and a BOM: opens directly in a Turkish Excel."""
    with path.open("w", encoding="utf-8-sig", newline="") as file:
        writer = csv.writer(file, delimiter=";")
        writer.writerow(
            ["Senaryo", "Süre (s)", "Sabit (Wh)", "Adaptif (Wh)", "Tasarruf (%)",
             "Lamba geçişi", "Tam aydınlık geçiş"]
        )
        for item in (*report.scenarios, report.night):
            numbers = (item.duration_s, item.fixed_wh, item.adaptive_wh, item.saving_percent)
            writer.writerow(
                [item.title]
                + [f"{number:.2f}".replace(".", ",") for number in numbers]
                + [item.passes, item.lit_passes]
            )


def write_html(report: Report, path: Path) -> None:
    template = Path(__file__).with_name("web") / "report.html"
    page = template.read_text(encoding="utf-8")
    for name, value in _page_parts(report).items():
        page = page.replace("{{" + name + "}}", value)
    path.write_text(page, encoding="utf-8")


def _page_parts(report: Report) -> dict[str, str]:
    config, night = report.config, report.night
    road, energy, control = config.road, config.energy, config.control
    lit_share = 100 * night.lit_passes / night.passes if night.passes else 100.0
    pedestrians = sum(hour.pedestrians for hour in report.hours)
    vehicles = sum(hour.vehicles for hour in report.hours)
    return {
        "saving": _tr(night.saving_percent, 1),
        "fixed_kwh": _tr(night.fixed_wh / 1000, 2),
        "adaptive_kwh": _tr(night.adaptive_wh / 1000, 2),
        "lit_share": _tr(lit_share, 1),
        "passes": _tr(night.passes),
        "hours_chart": _hours_chart(report),
        "hours_table": _table(
            ("Saat", "Yaya", "Araç", "Sabit (W)", "Adaptif (W)"),
            (
                (hour.label, _tr(hour.pedestrians), _tr(hour.vehicles),
                 _tr(road.lamp_count * energy.lamp_power_w), _tr(hour.adaptive_w))
                for hour in report.hours
            ),
        ),
        "scenarios_chart": _scenarios_chart(report.scenarios),
        "scenarios_table": _table(
            ("Senaryo", "Süre (s)", "Sabit (Wh)", "Adaptif (Wh)", "Tasarruf", "Aydınlık geçiş"),
            (
                (item.title, _tr(item.duration_s), _tr(item.fixed_wh, 1),
                 _tr(item.adaptive_wh, 1), "%" + _tr(item.saving_percent, 1),
                 f"{item.lit_passes} / {item.passes}")
                for item in report.scenarios
            ),
        ),
        "levels_table": _table(
            ("Taban parlaklık", "Adaptif (kWh)", "Tasarruf"),
            (
                ("%" + _tr(level * 100)
                 + (" (bu raporda kullanılan)" if level == control.base_level else ""),
                 _tr(result.adaptive_wh / 1000, 2), "%" + _tr(result.saving_percent, 1))
                for level, result in report.base_levels
            ),
        ),
        "assumptions": "".join(
            f"<li>{escape(text)}</li>"
            for text in (
                f"Yol {_tr(road.length_m)} m, {road.lamp_count} lamba, "
                f"aralık {_tr(road.lamp_spacing_m)} m.",
                f"Lamba gücü {_tr(energy.lamp_power_w)} W. PWM ile kısılan LED'in gücü "
                "parlaklıkla doğru orantılı kabul edildi.",
                f"Sensör ve kontrol birimi için adaptif sisteme lamba başına "
                f"{_tr(energy.overhead_power_w, 1)} W eklendi.",
                "Sabit aydınlatma: bütün lambalar gece boyunca %100.",
                f"Gece trafiği tahmini: {_tr(pedestrians)} yaya ve {_tr(vehicles)} araç. "
                "Gerçek sayım yapılınca değiştirilmeli.",
                "Bütün değerler simülasyondan gelir, gerçek ölçüm değildir.",
            )
        ),
    }


def _table(head: Iterable[str], rows: Iterable[Iterable[str]]) -> str:
    header = "".join(f'<th scope="col">{escape(cell)}</th>' for cell in head)
    body = "".join(
        "<tr>" + "".join(f"<td>{escape(cell)}</td>" for cell in row) + "</tr>" for row in rows
    )
    return (
        f'<div class="scroll"><table><thead><tr>{header}</tr></thead>'
        f"<tbody>{body}</tbody></table></div>"
    )


def _axis_step(maximum: float) -> float:
    """A round tick distance that gives three to six ticks."""
    step = 10.0 ** len(str(int(maximum)))
    while maximum / step < 3:
        step /= 2 if str(step).lstrip("0.").startswith(("1", "2")) else 2.5
    return step


def _hours_chart(report: Report) -> str:
    """Columns for the adaptive power of each hour under the fixed power line."""
    left, right, top, bottom = 48, 8, 28, 28
    width, height = 760, 280
    fixed_w = report.config.road.lamp_count * report.config.energy.lamp_power_w
    plot_width, plot_height = width - left - right, height - top - bottom
    peak = max([fixed_w, *(hour.adaptive_w for hour in report.hours)])

    def y(watts: float) -> float:
        return top + plot_height * (1 - watts / peak)

    parts = [
        f'<svg viewBox="0 0 {width} {height}" role="img" '
        'aria-label="Saatlere göre ortalama güç, sabit ve adaptif aydınlatma">'
    ]
    step = _axis_step(peak)
    tick = 0.0
    while tick <= peak:
        line = "axis" if tick == 0 else "grid"
        parts.append(
            f'<line class="{line}" x1="{left}" x2="{width - right}" '
            f'y1="{y(tick):.1f}" y2="{y(tick):.1f}"/>'
            f'<text class="tick" x="{left - 8}" y="{y(tick) + 4:.1f}" '
            f'text-anchor="end">{_tr(tick)}</text>'
        )
        tick += step

    band = plot_width / len(report.hours)
    bar = min(24.0, band - 2)
    values = [hour.adaptive_w for hour in report.hours]
    labelled = {values.index(max(values)), values.index(min(values))}
    for index, hour in enumerate(report.hours):
        x = left + band * index + (band - bar) / 2
        middle, bar_top = x + bar / 2, y(hour.adaptive_w)
        radius = min(4.0, max(y(0) - bar_top, 0) / 2)
        tip = (
            f"{_tr(hour.adaptive_w)} W adaptif|{_tr(fixed_w)} W sabit|"
            f"{hour.pedestrians} yaya, {hour.vehicles} araç"
        )
        parts.append(
            f'<g class="mark" tabindex="0" data-title="Saat {hour.label}" data-tip="{tip}">'
            f'<rect class="hit" x="{left + band * index:.1f}" y="{top}" '
            f'width="{band:.1f}" height="{plot_height}"/>'
            f'<path class="bar" d="M{x:.1f} {y(0):.1f}V{bar_top + radius:.1f}'
            f"q0 {-radius:.1f} {radius:.1f} {-radius:.1f}h{bar - 2 * radius:.1f}"
            f'q{radius:.1f} 0 {radius:.1f} {radius:.1f}V{y(0):.1f}z"/></g>'
        )
        if index in labelled:
            parts.append(
                f'<text class="value" x="{middle:.1f}" y="{bar_top - 6:.1f}" '
                f'text-anchor="middle">{_tr(hour.adaptive_w)}</text>'
            )
        parts.append(
            f'<text class="tick" x="{middle:.1f}" y="{height - 8}" '
            f'text-anchor="middle">{hour.label}</text>'
        )
    parts.append(
        f'<line class="reference" x1="{left}" x2="{width - right}" '
        f'y1="{y(fixed_w):.1f}" y2="{y(fixed_w):.1f}"/>'
        f'<text class="value" x="{width - right}" y="{y(fixed_w) - 8:.1f}" '
        f'text-anchor="end">Sabit aydınlatma: {_tr(fixed_w)} W</text></svg>'
    )
    return "".join(parts)


def _scenarios_chart(scenarios: tuple[Result, ...]) -> str:
    """One bar per scenario, longest saving first."""
    left, right, row, bar = 170, 56, 32, 18
    width, height = 760, row * len(scenarios) + 8
    scale = (width - left - right) / 100
    parts = [
        f'<svg viewBox="0 0 {width} {height}" role="img" '
        'aria-label="Senaryolara göre enerji tasarrufu yüzdesi">'
    ]
    ranked = sorted(scenarios, key=lambda item: item.saving_percent, reverse=True)
    for index, item in enumerate(ranked):
        y = 4 + row * index + (row - bar) / 2
        length = max(item.saving_percent, 0) * scale
        radius = min(4.0, length / 2)
        middle = y + bar / 2 + 4
        tip = (
            f"%{_tr(item.saving_percent, 1)} tasarruf|{_tr(item.adaptive_wh, 1)} Wh adaptif|"
            f"{_tr(item.fixed_wh, 1)} Wh sabit"
        )
        parts.append(
            f'<g class="mark" tabindex="0" data-title="{escape(item.title)}" data-tip="{tip}">'
            f'<rect class="hit" x="0" y="{4 + row * index}" width="{width}" height="{row}"/>'
            f'<text class="name" x="{left - 12}" y="{middle}" '
            f'text-anchor="end">{escape(item.title)}</text>'
            f'<path class="bar" d="M{left} {y}h{length - radius:.1f}'
            f"q{radius:.1f} 0 {radius:.1f} {radius:.1f}v{bar - 2 * radius:.1f}"
            f'q0 {radius:.1f} {-radius:.1f} {radius:.1f}H{left}z"/>'
            f'<text class="value" x="{left + length + 8:.1f}" y="{middle}">'
            f"%{_tr(item.saving_percent)}</text></g>"
        )
    parts.append(f'<line class="axis" x1="{left}" x2="{left}" y1="0" y2="{height}"/></svg>')
    return "".join(parts)
