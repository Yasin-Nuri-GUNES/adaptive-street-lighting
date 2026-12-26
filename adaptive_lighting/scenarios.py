"""Ready-made situations to test the system with.

Titles and descriptions are shown to the user and therefore Turkish.
"""

from __future__ import annotations

import random
from dataclasses import dataclass

from .config import RoadConfig
from .detection import ObjectKind
from .world import Actor, Leg

WALK = 1.4  # m/s, about 5 km/h
KMH = 1 / 3.6
_TAIL_S = 8.0  # Time to watch the lamps dim after the last object left.


@dataclass(frozen=True)
class Scenario:
    name: str
    title: str
    description: str
    duration_s: float
    actors: tuple[Actor, ...] = ()
    outages_s: tuple[tuple[float, float], ...] = ()  # The sensor is silent in between.


def _pedestrian(road: RoadConfig, id: int, at_s: float, *legs: Leg) -> Actor:
    return _actor(road, id, ObjectKind.PEDESTRIAN, at_s, *legs)


def _vehicle(road: RoadConfig, id: int, at_s: float, *legs: Leg) -> Actor:
    return _actor(road, id, ObjectKind.VEHICLE, at_s, *legs)


def _actor(road: RoadConfig, id: int, kind: ObjectKind, at_s: float, *legs: Leg) -> Actor:
    start = 0.0 if legs[0].velocity_mps > 0 else road.length_m
    return Actor(id, kind, at_s, start, legs)


def _until_all_left(road: RoadConfig, actors: tuple[Actor, ...]) -> float:
    return max(actor.leaves_at_s(road) for actor in actors) + _TAIL_S


def build_scenarios(road: RoadConfig) -> dict[str, Scenario]:
    """All short scenarios by name, in the order they are shown."""

    def scenario(name, title, description, *actors, outages=()):
        return Scenario(
            name, title, description, _until_all_left(road, actors), actors, outages
        )

    def pedestrian(id, at_s, *legs):
        return _pedestrian(road, id, at_s, *legs)

    def vehicle(id, at_s, *legs):
        return _vehicle(road, id, at_s, *legs)

    scenarios = (
        scenario(
            "tek-yaya",
            "Tek yaya",
            "Bir yaya yolu baştan sona yürür.",
            pedestrian(1, 2, Leg(WALK)),
        ),
        scenario(
            "hizli-arac",
            "Hızlı araç",
            "70 km/sa hızla giden bir araç; lambalar o gelmeden yanmalı.",
            vehicle(1, 2, Leg(70 * KMH)),
        ),
        scenario(
            "karsilikli-yayalar",
            "Karşılıklı iki yaya",
            "İki yaya zıt yönlerden gelip birbirinin yanından geçer.",
            pedestrian(1, 2, Leg(WALK)),
            pedestrian(2, 6, Leg(-1.2)),
        ),
        scenario(
            "yaya-ve-arac",
            "Yaya ve araç",
            "Yaya yürürken iki yönden araç geçer.",
            pedestrian(1, 2, Leg(WALK)),
            vehicle(2, 50, Leg(50 * KMH)),
            vehicle(3, 95, Leg(-40 * KMH)),
        ),
        scenario(
            "duran-yaya",
            "Duran yaya",
            "Yaya yolun ortasında 30 saniye bekler, ışık sönmemeli.",
            pedestrian(1, 2, Leg(WALK, 100), Leg(0, 30), Leg(WALK)),
        ),
        scenario(
            "geri-donen-yaya",
            "Geri dönen yaya",
            "Yaya yarı yolda fikrini değiştirip geri döner.",
            pedestrian(1, 2, Leg(WALK, 80), Leg(-WALK)),
        ),
        scenario(
            "yogun-aksam",
            "Yoğun akşam",
            "Birkaç yaya ve araç kısa aralıklarla yola girer.",
            pedestrian(1, 0, Leg(WALK)),
            pedestrian(2, 15, Leg(-1.3)),
            pedestrian(3, 60, Leg(1.1)),
            vehicle(4, 10, Leg(50 * KMH)),
            vehicle(5, 35, Leg(-50 * KMH)),
            vehicle(6, 70, Leg(30 * KMH)),
            vehicle(7, 72, Leg(-60 * KMH)),
            vehicle(8, 120, Leg(50 * KMH)),
        ),
        scenario(
            "sensor-arizasi",
            "Sensör arızası",
            "Sensör 30. ile 60. saniye arasında susar; yol tam aydınlanmalı.",
            pedestrian(1, 2, Leg(WALK)),
            outages=((30.0, 60.0),),
        ),
        Scenario("bos-yol", "Boş yol", "Bir dakika boyunca kimse geçmez.", 60.0),
    )
    return {item.name: item for item in scenarios}


NIGHT_START_HOUR = 18
# Assumed traffic of a quiet street: (pedestrians, vehicles) per hour from 18:00
# to 06:00. Replace with real counts to get a meaningful yearly estimate.
NIGHT_TRAFFIC = (
    (60, 120), (50, 100), (40, 80), (30, 60), (20, 40), (12, 25),
    (8, 15), (4, 8), (3, 5), (2, 4), (4, 8), (12, 30),
)


def build_night(road: RoadConfig, seed: int = 1) -> Scenario:
    """A whole winter night with random arrivals; the same seed gives the same night."""
    rng = random.Random(seed)
    arrivals = []
    for hour, (pedestrians, vehicles) in enumerate(NIGHT_TRAFFIC):
        for kind, count, low, high in (
            (ObjectKind.PEDESTRIAN, pedestrians, 1.0, 1.7),
            (ObjectKind.VEHICLE, vehicles, 30 * KMH, 60 * KMH),
        ):
            for _ in range(count):
                velocity = rng.uniform(low, high) * rng.choice((-1, 1))
                arrivals.append(((hour + rng.random()) * 3600, kind, velocity))
    arrivals.sort(key=lambda arrival: arrival[0])
    actors = tuple(
        _actor(road, index, kind, at_s, Leg(velocity))
        for index, (at_s, kind, velocity) in enumerate(arrivals, start=1)
    )
    return Scenario(
        "gece",
        "Bütün gece",
        "18.00-06.00 arası, varsayılan trafik yoğunluğuyla.",
        len(NIGHT_TRAFFIC) * 3600.0,
        actors,
    )
