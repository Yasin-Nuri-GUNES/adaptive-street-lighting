"""The simulated truth: who really is on the road, whatever the sensor reports."""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Iterable

from .config import RoadConfig
from .detection import ObjectKind


@dataclass(frozen=True)
class Leg:
    """A stretch of movement at a constant velocity (0 means standing still)."""

    velocity_mps: float
    duration_s: float = math.inf  # The last leg usually runs until the road ends.


@dataclass(frozen=True)
class Actor:
    id: int
    kind: ObjectKind
    enter_at_s: float
    start_m: float
    legs: tuple[Leg, ...]

    def state_at(self, now_s: float) -> "ObjectState | None":
        """Where the actor is, or ``None`` before it enters."""
        remaining = now_s - self.enter_at_s
        if remaining < 0:
            return None
        position, velocity = self.start_m, 0.0
        for leg in self.legs:
            velocity = leg.velocity_mps
            if remaining <= leg.duration_s:
                return ObjectState(self.id, self.kind, position + velocity * remaining, velocity)
            position += velocity * leg.duration_s
            remaining -= leg.duration_s
        return ObjectState(self.id, self.kind, position, 0.0)

    def leaves_at_s(self, road: RoadConfig) -> float:
        """When the actor walks or drives off the road (infinite if it never does)."""
        now, position = self.enter_at_s, self.start_m
        for leg in self.legs:
            if leg.velocity_mps:
                edge = road.length_m if leg.velocity_mps > 0 else 0.0
                until_edge = (edge - position) / leg.velocity_mps
                if until_edge <= leg.duration_s:
                    return now + until_edge
            now += leg.duration_s
            position += leg.velocity_mps * leg.duration_s if leg.velocity_mps else 0.0
        return math.inf


@dataclass(frozen=True)
class ObjectState:
    id: int
    kind: ObjectKind
    position_m: float
    velocity_mps: float


class World:
    def __init__(self, road: RoadConfig, actors: Iterable[Actor] = ()) -> None:
        self._road = road
        self._waiting = sorted(actors, key=lambda actor: actor.enter_at_s, reverse=True)
        self._present: list[Actor] = []
        self._next_id = max((actor.id for actor in self._waiting), default=0) + 1
        self.objects: tuple[ObjectState, ...] = ()

    @property
    def empty(self) -> bool:
        """Nobody is on the road and nobody is on the way."""
        return not self._waiting and not self._present

    @property
    def count(self) -> int:
        """Objects on the road, including those added since the last step."""
        return len(self._present)

    def add(self, kind: ObjectKind, now_s: float, velocity_mps: float) -> None:
        """Send one more object onto the road, from the end its velocity points away from."""
        start = 0.0 if velocity_mps > 0 else self._road.length_m
        self._present.append(Actor(self._next_id, kind, now_s, start, (Leg(velocity_mps),)))
        self._next_id += 1

    def advance(self, now_s: float) -> tuple[ObjectState, ...]:
        while self._waiting and self._waiting[-1].enter_at_s <= now_s:
            self._present.append(self._waiting.pop())
        present, objects = [], []
        for actor in self._present:
            state = actor.state_at(now_s)
            if state is not None and self._road.contains(state.position_m):
                present.append(actor)
                objects.append(state)
        self._present = present
        self.objects = tuple(objects)
        return self.objects
