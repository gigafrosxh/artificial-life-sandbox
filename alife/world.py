"""Closed sensorimotor loop and experiment state."""

import csv
import gzip
import io
import json
import math
import os
import time
from collections import deque
from dataclasses import asdict, dataclass, field
from pathlib import Path

import mujoco as mj
import numpy as np

from .brain import Brain, DELAY, READOUT, STEP_MS
from .connectome import INPUTS
from .learning import ODORS, Conditioning, features, response
from .native import tick_native
from .physics import DT, LIMIT, OBSTACLES, SLOTS, Physics

SAVE_FORMAT = 1
DAY = 180.0
CSV_COLUMNS = ("time", "organism", "body", "x", "y", "z", "yaw", "speed", "distance",
               "hunger", "thirst", "energy", "food_intake", "water_intake", "spikes",
               "light", "temperature", *INPUTS, *READOUT, "conditioned_feed")
LEGACY_CSV_COLUMNS = tuple(key for key in CSV_COLUMNS if key not in (*ODORS, "dm1", "dm2", "orn_a", "orn_b", "conditioned_feed"))


@dataclass
class Organism:
    slot: int
    kind: str
    brain: Brain
    hunger: float = .44
    thirst: float = .35
    energy: float = .86
    touch: float = 0.0
    looming: float = 0.0
    sugar_pulse: float = 0.0
    reward: float = 0.0
    distance: float = 0.0
    food_intake: float = 0.0
    water_intake: float = 0.0
    odor_a: float = 0.0
    odor_b: float = 0.0
    memory: list = field(default_factory=lambda: [0., 0.])
    conditioned_feed: float = 0.
    conditioning: Conditioning | None = None
    inputs: dict = field(default_factory=lambda: dict.fromkeys(INPUTS, 0.0))
    outputs: dict = field(default_factory=lambda: dict.fromkeys(READOUT, 0.0))

    @property
    def name(self):
        return f"{self.kind}-{self.slot}"


class World:
    def __init__(self, graph, seed=4070):
        self.graph = graph
        self.seed = seed
        self.physics = Physics()
        self.organisms = {}
        self.resources = [
            {"id": 0, "kind": "food", "x": 1.3, "y": .7, "amount": 1.0},
            {"id": 1, "kind": "water", "x": -2., "y": 2.8, "amount": 1.0},
            {"id": 2, "kind": "food", "x": 7.3, "y": 5.3, "amount": 1.0},
            {"id": 3, "kind": "water", "x": -7., "y": -6.8, "amount": 1.0},
        ]
        self.next_resource = len(self.resources)
        self.next_seed = 0
        self.running = False
        self.speed = 1.0
        self.gain = 1.0
        self.temperature = 23.0
        self.day_cycle = True
        self.plasticity = False
        self.player_vector = (0., 0.)
        self.player_deadline = 0.
        self.steps = 0
        self.history = deque(maxlen=21600)

    @property
    def daylight(self):
        if not self.day_cycle:
            return 1.0
        return .12 + .88 * (.5 + .5 * math.cos(2 * math.pi * self.steps * DT / DAY))

    def spawn(self, kind, x=0., y=0.):
        if kind not in {"fly", "humanoid"}:
            raise ValueError("Choose Fly or Humanoid.")
        if len(self.organisms) >= SLOTS:
            raise ValueError(f"Maximum of {SLOTS} brains per arena.")
        slot = next(i for i in range(SLOTS) if i not in self.organisms)
        animal = Organism(slot, kind, Brain(self.graph, self.seed + self.next_seed))
        animal.brain.plasticity = self.plasticity
        self.next_seed += 1
        self.physics.activate(animal.name, x, y)
        self.organisms[slot] = animal
        return slot

    def resources_near(self, x, y):
        result = {"food": (None, float("inf")), "water": (None, float("inf"))}
        for item in self.resources:
            if item["amount"] <= 0:
                continue
            distance = math.hypot(x - item["x"], y - item["y"])
            if distance < result[item["kind"]][1]:
                result[item["kind"]] = (item, distance)
        return result

    def sensors(self, animal, light, temperature, obstacles):
        q, dq, _ = self.physics.state(animal.name)
        near = self.resources_near(q[0], q[1])
        food, food_dist = near["food"]
        water, water_dist = near["water"]
        loom = [animal.looming, animal.looming]
        for i, center in enumerate(obstacles):
            dx, dy = center - q[:2]
            angle = (math.atan2(dy, dx) - q[3] + math.pi) % (2 * math.pi) - math.pi
            if abs(angle) >= 1.8:
                continue
            distance = max(math.hypot(dx, dy), .25)
            radius = max(OBSTACLES[i][2:4])
            obstacle_id = self.physics.model.joint(f"obstacle-{i}-x").dofadr[0]
            obstacle_v = self.physics.data.qvel[obstacle_id:obstacle_id + 2]
            closing = max(0., float(np.dot(dq[:2] - obstacle_v, (dx, dy))) / distance)
            angular = radius * closing / (distance**2 + radius**2)
            eye = int(angle < 0)
            loom[eye] = max(loom[eye], min(1., angular * light * 1.8))

        # Contact signals come from MuJoCo's actual contact pairs, excluding the floor.
        body = self.physics.model.body(animal.name).id
        geom_bodies = self.physics.model.geom_bodyid
        for contact in self.physics.data.contact:
            a, b = contact.geom
            if a and b and body in (geom_bodies[a], geom_bodies[b]):
                animal.touch = max(animal.touch, .18)
        levels = {
            "sugar": max(animal.sugar_pulse, max(0., 1 - food_dist / 1.55) * (.65 + .35 * animal.hunger)),
            "water": max(0., 1 - water_dist / 1.15) * (.6 + .4 * animal.thirst),
            "loom_left": loom[0], "loom_right": loom[1], "touch": animal.touch,
            "warm": min(1., max(0., (temperature - 27) / 10)),
            "cold": min(1., max(0., (20 - temperature) / 10)),
            "odor_a": animal.odor_a,
            "odor_b": animal.odor_b,
        }
        scale = (170, 105, 78, 78, 35, 85, 85, 140, 140)
        animal.inputs = {name: min(250., self.gain * rate * levels[name])
                         for name, rate in zip(INPUTS, scale)}
        return food, food_dist, water, water_dist

    def advance(self):
        light = self.daylight
        temperature = self.temperature + 5. * (light - .5)
        obstacles = self.physics.obstacle_positions()
        for animal in self.organisms.values():
            food, food_dist, water, water_dist = self.sensors(animal, light, temperature, obstacles)
            trial = animal.conditioning
            testing = trial is not None and trial.active
            if testing:
                animal.inputs = trial.stimuli(animal.inputs)
            animal.outputs, _ = animal.brain.advance(animal.inputs, round(DT * 1000 / STEP_MS),
                                                     0. if testing else animal.reward)
            out = animal.outputs
            animal.conditioned_feed = response(animal.memory, features(out))
            if testing:
                trial.observe(out, animal.memory)
            feed = max(min(1., out["feed"] / 12.), animal.conditioned_feed)
            forward = min(1., out["walk"] / 23.) * (.25 + .75 * animal.energy)
            steer = min(1., max(-1., (out["left"] - out["right"]) / 20.))
            jump = min(1., out["escape"] / 12.)
            self.physics.drive(animal.name, forward, steer, jump)
            consumed = 0. if testing else self.consume(food, food_dist, feed, .68)
            hydrated = 0. if testing else self.consume(water, water_dist, feed, .72)
            animal.reward = min(1., (consumed + hydrated) * 100) - .2 * animal.touch
            animal.food_intake += consumed
            animal.water_intake += hydrated
            animal.hunger = min(1., max(0., animal.hunger + .006 * DT - consumed))
            animal.thirst = min(1., max(0., animal.thirst + (.005 + .009 * forward) * DT - hydrated))
            animal.energy = min(1., max(0., animal.energy - (.002 + .022 * forward + .026 * jump) * DT + consumed))
            animal.touch *= .965
            animal.looming *= .975
            animal.sugar_pulse *= .982
            animal.odor_a *= .965
            animal.odor_b *= .965
        vector = self.player_vector if time.monotonic() < self.player_deadline else (0., 0.)
        self.physics.control_player(*vector)
        self.physics.advance()
        self.steps += 1
        for animal in self.organisms.values():
            _, dq, _ = self.physics.state(animal.name)
            animal.distance += math.hypot(*dq[:2]) * DT
            if self.steps % 10 == 0:
                sample = self.telemetry(animal)
                self.history.append(tuple(sample[key] for key in CSV_COLUMNS))

    @staticmethod
    def consume(item, distance, drive, reach):
        if item is None or distance >= reach:
            return 0.
        amount = min(item["amount"], drive * .48 * DT)
        item["amount"] -= amount
        return amount

    def telemetry(self, animal):
        q, dq, _ = self.physics.state(animal.name)
        return {
            "organism": animal.slot, "body": animal.kind, "time": round(self.steps * DT, 3),
            "x": float(q[0]), "y": float(q[1]), "z": float(q[2]), "yaw": float(q[3]),
            "speed": math.hypot(*dq[:2]), "distance": animal.distance, "hunger": animal.hunger,
            "thirst": animal.thirst, "energy": animal.energy, "food_intake": animal.food_intake,
            "water_intake": animal.water_intake, "spikes": animal.brain.spike_total,
            "light": self.daylight, "temperature": self.temperature + 5 * (self.daylight - .5),
            **animal.inputs, **animal.outputs, "raster": animal.brain.raster,
            "conditioned_feed": animal.conditioned_feed,
            "learning": animal.conditioning.summary() if animal.conditioning else None,
            "neural_ms": round(animal.brain.tick * STEP_MS, 1),
        }

    def snapshot(self):
        return {
            "ready": True, "time": round(self.steps * DT, 3), "running": self.running, "speed": self.speed,
            "gain": self.gain, "temperature": self.temperature, "day_cycle": self.day_cycle,
            "plasticity": self.plasticity, "light": self.daylight, "resources": self.resources,
            "population": len(self.graph.roots), "edges": len(self.graph.targets),
            "backend": "Rust" if tick_native else "NumPy",
            "ports": {key: len(ids) for key, ids in self.graph.ports.items()},
            "player": "player" in self.physics.active, "geometries": self.physics.geometry(),
            "animals": [self.telemetry(animal) for animal in self.organisms.values()],
        }

    def export(self):
        stream = io.StringIO(newline="")
        writer = csv.writer(stream)
        writer.writerow(CSV_COLUMNS)
        writer.writerows(self.history)
        return stream.getvalue()

    def export_learning(self):
        stream = io.StringIO(newline="")
        writer = csv.DictWriter(stream, ("organism", "trial", "phase", "odor", "reward",
                                         "response", "mn9_hz", "orn_pattern_a", "orn_pattern_b",
                                         "dm1_hz", "dm2_hz"))
        writer.writeheader()
        for slot, animal in self.organisms.items():
            if animal.conditioning:
                writer.writerows(dict(row, organism=slot) for row in animal.conditioning.trials)
        return stream.getvalue()

    def save(self, path: Path):
        spec = mj.mjtState.mjSTATE_INTEGRATION
        state = np.empty(mj.mj_stateSize(self.physics.model, spec))
        mj.mj_getState(self.physics.model, self.physics.data, state, spec)
        world_fields = ("seed", "next_resource", "next_seed", "speed", "gain", "temperature",
                        "day_cycle", "plasticity", "steps", "resources")
        payload = {key: getattr(self, key) for key in world_fields}
        payload.update(format=SAVE_FORMAT, flywire=783, physics=state.tolist(), history=list(self.history),
                       player="player" in self.physics.active, animals=[])
        for animal in self.organisms.values():
            brain = animal.brain
            row = {key: value for key, value in vars(animal).items() if key != "brain"}
            if animal.conditioning:
                row["conditioning"] = asdict(animal.conditioning)
            row["brain"] = {"tick": brain.tick, "spike_total": brain.spike_total, "raster": brain.raster,
                            "rng": brain.rng.bit_generator.state,
                            "pending": [events.tolist() for events in brain.pending]}
            for key in ("v", "g", "until", "gains", "output_trace"):
                row["brain"][key] = getattr(brain, key).tolist()
            payload["animals"].append(row)
        temp = path.with_suffix(".tmp")
        try:
            with gzip.open(temp, "wt", encoding="utf-8", compresslevel=3) as stream:
                json.dump(payload, stream, separators=(",", ":"), allow_nan=False)
            os.replace(temp, path)
        finally:
            temp.unlink(missing_ok=True)

    @classmethod
    def restore(cls, graph, path):
        with gzip.open(path, "rt", encoding="utf-8") as stream:
            payload = json.load(stream)
        if payload["format"] != SAVE_FORMAT or payload["flywire"] != 783:
            raise ValueError("Incompatible checkpoint.")
        world = cls(graph)
        for key in ("seed", "next_resource", "next_seed", "speed", "gain", "temperature",
                    "day_cycle", "plasticity", "steps", "resources"):
            setattr(world, key, payload[key])
        for row in payload["history"]:
            if len(row) == len(LEGACY_CSV_COLUMNS):
                old = dict(zip(LEGACY_CSV_COLUMNS, row))
                row = [old.get(key, 0.) for key in CSV_COLUMNS]
            world.history.append(tuple(row))
        for row in payload["animals"]:
            saved = row.pop("brain")
            brain = Brain(graph)
            brain.plasticity = world.plasticity
            brain.rng.bit_generator.state = saved["rng"]
            for key in ("tick", "spike_total", "raster"):
                setattr(brain, key, saved[key])
            for key in ("v", "g", "until", "gains"):
                getattr(brain, key)[:] = saved[key]
            brain.output_trace[:len(saved["output_trace"])] = saved["output_trace"]
            queue = [np.asarray(events, dtype=np.int64) for events in saved["pending"]]
            if len(queue) != DELAY or any(events.ndim != 1 or np.any(events < 0)
                                          or np.any(events >= len(graph.roots)) for events in queue):
                raise ValueError("Invalid pending spikes in checkpoint.")
            brain.pending = [events.astype(np.int32) for events in queue]
            row["inputs"] = dict.fromkeys(INPUTS, 0.) | row["inputs"]
            row["outputs"] = dict.fromkeys(READOUT, 0.) | row["outputs"]
            if row.get("conditioning"):
                row["conditioning"] = Conditioning(**row["conditioning"])
            animal = Organism(brain=brain, **row)
            world.physics.activate(animal.name, 0., 0.)
            world.organisms[animal.slot] = animal
        if payload["player"]:
            world.physics.activate("player", 0., 0.)
        spec = mj.mjtState.mjSTATE_INTEGRATION
        state = np.array(payload["physics"], dtype=np.float64)
        if state.shape != (mj.mj_stateSize(world.physics.model, spec),) or not np.isfinite(state).all():
            raise ValueError("Invalid MuJoCo checkpoint.")
        mj.mj_setState(world.physics.model, world.physics.data, state, spec)
        mj.mj_forward(world.physics.model, world.physics.data)
        return world

    def action(self, command):
        action = command["action"]
        def number(key, low, high):
            value = float(command[key])
            if not math.isfinite(value):
                raise ValueError(f"Invalid value for {key}.")
            return min(high, max(low, value))

        def point():
            return number("x", -LIMIT + 2, LIMIT - 2), number("y", -LIMIT + 2, LIMIT - 2)

        if action == "run":
            self.running = not self.running
        elif action == "step":
            if self.running:
                raise ValueError("Pause before stepping.")
            for _ in range(10):
                self.advance()
        elif action == "spawn":
            return self.spawn(command["kind"], *point())
        elif action == "remove":
            animal = self.organisms.pop(int(command["slot"]))
            self.physics.deactivate(animal.name)
        elif action in {"food", "water"}:
            if len(self.resources) >= 120:
                self.resources = [item for item in self.resources if item["amount"] > 0]
            if len(self.resources) >= 120:
                raise ValueError("Arena resource limit reached.")
            x, y = point()
            self.resources.append({"id": self.next_resource, "kind": action, "x": x, "y": y, "amount": 1.})
            self.next_resource += 1
        elif action == "move":
            index = int(command["index"])
            if index not in range(len(OBSTACLES)):
                raise ValueError("Invalid obstacle.")
            self.physics.move_obstacle(index, *point())
        elif action in {"touch", "loom", "taste"}:
            target = self.organisms[int(command["slot"])]
            setattr(target, {"touch": "touch", "loom": "looming", "taste": "sugar_pulse"}[action], 1.)
        elif action in ODORS:
            setattr(self.organisms[int(command["slot"])], action, 1.)
        elif action == "condition":
            animal = self.organisms[int(command["slot"])]
            if animal.conditioning and animal.conditioning.active:
                raise ValueError("Für dieses Tier läuft bereits ein Lernversuch.")
            if command["odor"] not in {"A", "B"}:
                raise ValueError("Wähle Duft A oder B.")
            animal.conditioning = Conditioning(int(command["odor"] == "B"))
            self.running = True
        elif action == "condition_stop":
            trial = self.organisms[int(command["slot"])].conditioning
            if trial and trial.active:
                trial.stopped = True
        elif action == "player":
            if "player" in self.physics.active:
                self.physics.deactivate("player")
            else:
                self.physics.activate("player", *point())
            self.player_vector = (0., 0.)
        elif action == "walk":
            self.player_vector = (number("x", -1, 1), number("y", -1, 1))
            self.player_deadline = time.monotonic() + .35
        elif action == "settings":
            self.speed = number("speed", .25, 4)
            self.gain = number("gain", 0, 3)
            self.temperature = number("temperature", 5, 42)
            self.day_cycle = command.get("day_cycle") is True
            self.plasticity = command.get("plasticity") is True
            for animal in self.organisms.values():
                animal.brain.plasticity = self.plasticity
        else:
            raise ValueError("Unknown action.")
