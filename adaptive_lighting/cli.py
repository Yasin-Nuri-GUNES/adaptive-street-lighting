"""Command line interface. Texts are Turkish because the team uses them."""

from __future__ import annotations

import argparse
import math
import sys
from contextlib import nullcontext
from pathlib import Path
from typing import Sequence

from .config import ControlConfig, EnergyConfig, RoadConfig, SystemConfig
from .detection import ObjectKind
from .live import LiveSession
from .report import collect, write_csv, write_html
from .scenarios import build_scenarios
from .sensors import (
    NO_NOISE,
    REALISTIC_NOISE,
    RecordingSensor,
    ReplaySensor,
    load_frames,
)
from .server import serve
from .simulation import Simulation, Snapshot

KIND_NAMES = {ObjectKind.PEDESTRIAN: "yaya", ObjectKind.VEHICLE: "araç"}


def main(arguments: Sequence[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        # Redirected output on Windows would otherwise fail on arrows.
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    parser = _build_parser()
    options = parser.parse_args(arguments or sys.argv[1:] or ["live"])
    if options.length < options.spacing:
        parser.error("yol, lambalar arası mesafeden kısa olamaz")
    try:
        options.config = SystemConfig(
            road=RoadConfig(options.length, options.spacing),
            control=ControlConfig(base_level=options.base_level / 100),
            energy=EnergyConfig(lamp_power_w=options.lamp_power),
        )
        return options.command(options)
    except FileNotFoundError as error:
        print(f"Hata: dosya veya klasör bulunamadı: {error.filename}", file=sys.stderr)
        return 1
    except (ValueError, OSError) as error:
        print(f"Hata: {error}", file=sys.stderr)
        return 1


def _percent(text: str) -> float:
    value = float(text)
    if not 0 <= value <= 100:
        raise argparse.ArgumentTypeError("0 ile 100 arasında olmalı")
    return value


def _positive(text: str) -> float:
    value = float(text)
    if not 0 < value < math.inf:
        raise argparse.ArgumentTypeError("0'dan büyük olmalı")
    return value


def _build_parser() -> argparse.ArgumentParser:
    common = argparse.ArgumentParser(add_help=False)
    group = common.add_argument_group("sistem ayarları")
    group.add_argument(
        "--base-level", type=_percent, default=10, metavar="YÜZDE",
        help="yol boşken lamba parlaklığı (varsayılan: 10)",
    )
    group.add_argument(
        "--lamp-power", type=_positive, default=60, metavar="WATT",
        help="bir lambanın tam güçteki tüketimi (varsayılan: 60)",
    )
    group.add_argument(
        "--length", type=_positive, default=300, metavar="METRE",
        help="yol uzunluğu (varsayılan: 300)",
    )
    group.add_argument(
        "--spacing", type=_positive, default=25, metavar="METRE",
        help="lambalar arası mesafe (varsayılan: 25)",
    )

    parser = argparse.ArgumentParser(
        prog="python -m adaptive_lighting",
        description="Sahte sensör verisiyle çalışan adaptif yol aydınlatması prototipi.",
    )
    commands = parser.add_subparsers(title="komutlar", required=True)

    live = commands.add_parser(
        "live", parents=[common], help="canlı ekranı tarayıcıda açar (varsayılan komut)"
    )
    live.add_argument("--port", type=int, default=8000, help="varsayılan: 8000")
    live.add_argument(
        "--no-browser", action="store_true", help="tarayıcıyı kendiliğinden açmaz"
    )
    live.add_argument(
        "--replay", type=Path, metavar="DOSYA",
        help="kayıtlı sensör verisini canlı ekranda oynatır",
    )
    live.set_defaults(command=_live)

    show = commands.add_parser("list", parents=[common], help="senaryoları listeler")
    show.set_defaults(command=_list)

    run = commands.add_parser(
        "run", parents=[common], help="bir senaryoyu terminalde çalıştırır"
    )
    run.add_argument("scenario", nargs="?", default="tek-yaya", help="senaryo adı")
    run.add_argument("--noise", action="store_true", help="sensöre ölçüm hatası ekler")
    run.add_argument(
        "--record", type=Path, metavar="DOSYA",
        help="sensör verisini JSON Lines dosyasına kaydeder",
    )
    run.add_argument(
        "--replay", type=Path, metavar="DOSYA",
        help="senaryo yerine kayıtlı sensör verisini oynatır",
    )
    run.set_defaults(command=_run)

    report = commands.add_parser(
        "report", parents=[common], help="enerji karşılaştırma raporu oluşturur"
    )
    report.add_argument(
        "--output", type=Path, default=Path("reports"), metavar="KLASÖR",
        help="raporun yazılacağı klasör (varsayılan: reports)",
    )
    report.set_defaults(command=_report)
    return parser


def _live(options: argparse.Namespace) -> int:
    if options.replay:
        frames = load_frames(options.replay)
        session = LiveSession(options.config, frames, options.replay.name)
    else:
        session = LiveSession(options.config)
    serve(session, options.port, not options.no_browser)
    return 0


def _list(options: argparse.Namespace) -> int:
    for scenario in build_scenarios(options.config.road).values():
        print(f"{scenario.name:<20}{scenario.duration_s:>5.0f} s  {scenario.description}")
    return 0


def _run(options: argparse.Namespace) -> int:
    config = options.config
    if options.replay:
        sensor = ReplaySensor(load_frames(options.replay))
        simulation = Simulation(config, sensor)
        title, duration = f"Kayıt: {options.replay.name}", sensor.duration_s
    else:
        scenarios = build_scenarios(config.road)
        if options.scenario not in scenarios:
            raise ValueError(
                f"'{options.scenario}' diye bir senaryo yok. Olanlar: {', '.join(scenarios)}"
            )
        scenario = scenarios[options.scenario]
        noise = REALISTIC_NOISE if options.noise else NO_NOISE
        simulation = Simulation.from_scenario(scenario, config, noise=noise)
        title, duration = f"Senaryo: {scenario.title}", scenario.duration_s

    recording = (
        options.record.open("w", encoding="utf-8", newline="\n")
        if options.record
        else nullcontext()
    )
    with recording as file:
        if file is not None:
            simulation.sensor = RecordingSensor(simulation.sensor, file)
        print(title)
        print("Lambaların parlaklığı (%) ve sensörün gördükleri:\n")
        lamps = "".join(f"{f'L{n + 1}':>5}" for n in range(config.road.lamp_count))
        print(f"{'süre':>7}{lamps}")
        interval = max(duration / 24, 1.0)
        next_line = 0.0
        for snapshot in simulation.run(duration):
            if snapshot.time_s >= next_line:
                print(_timeline_row(snapshot))
                next_line += interval
    print(_summary(simulation))
    if options.record:
        print(f"Sensör verisi kaydedildi: {options.record}")
    return 0


def _report(options: argparse.Namespace) -> int:
    print("Senaryolar ve 12 saatlik gece hesaplanıyor, yarım dakika kadar sürer.")
    report = collect(options.config, progress=lambda text: print(f"  {text}", flush=True))
    options.output.mkdir(parents=True, exist_ok=True)
    page = options.output / "enerji-raporu.html"
    table = options.output / "enerji-raporu.csv"
    write_html(report, page)
    write_csv(report, table)
    print(f"\nGece boyunca tasarruf: {report.night.saving_percent:.1f} %")
    print(f"Rapor: {page.resolve()}\nTablo: {table.resolve()}")
    return 0


def _timeline_row(snapshot: Snapshot) -> str:
    levels = "".join(f"{level * 100:>5.0f}" for level in snapshot.levels)
    if snapshot.failsafe:
        seen = "SENSÖR YOK, güvenli mod"
    else:
        seen = ", ".join(
            f"{KIND_NAMES[track.kind]} {track.position_m:.0f} m "
            + ("→" if track.velocity_mps > 0 else "←" if track.velocity_mps < 0 else "■")
            for track in snapshot.tracks
        )
    return f"{snapshot.time_s:>5.0f} s{levels}   {seen}".rstrip()


def _summary(simulation: Simulation) -> str:
    energy, passes = simulation.energy, simulation.passes
    lines = [
        "",
        f"Sabit aydınlatma:    {energy.fixed_wh:8.2f} Wh",
        f"Adaptif aydınlatma:  {energy.adaptive_wh:8.2f} Wh",
        f"Tasarruf:            {energy.saving_percent:8.1f} %",
    ]
    if passes.total:
        lines.append(
            f"Lamba altından {passes.total} geçişin {passes.lit} tanesinde lamba tam yanıyordu."
        )
    return "\n".join(lines)
