"""Incremental, event-routed Shiu LIF dynamics with private per-animal state."""

import math

import numpy as np

from .connectome import INPUTS, OUTPUTS, PROJECTIONS
from .native import tick_native

STEP_MS = 0.1
DELAY = 18
REFRACTORY = 22
REST = -52.0
THRESHOLD = -45.0
MEMBRANE_DECAY = math.exp(-STEP_MS / 20)
SYNAPSE_DECAY = math.exp(-STEP_MS / 5)
COUPLING = (MEMBRANE_DECAY - SYNAPSE_DECAY) / 3
EVENT_DECAY = math.exp(-STEP_MS / 160)
SENSORY_READOUT = ("orn_a", "orn_b")
READOUT = (*OUTPUTS, *PROJECTIONS, *SENSORY_READOUT)


class Brain:
    def __init__(self, graph, seed=0, native=None):
        self.graph = graph
        self.native = tick_native if native is None else native
        size = len(graph.roots)
        self.v = np.full(size, REST, dtype=np.float32)
        self.g = np.zeros(size, dtype=np.float32)
        self.until = np.zeros(size, dtype=np.int64)
        self.pending = [np.empty(0, dtype=np.int32) for _ in range(DELAY)]
        delays = np.full(size, REFRACTORY, dtype=np.int64)
        for name in INPUTS:
            delays[graph.ports[name]] = 0
        self.refractory = delays
        self.inputs = np.concatenate([graph.ports[name] for name in INPUTS])
        self.input_labels = np.repeat(np.arange(len(INPUTS)), [len(graph.ports[name]) for name in INPUTS])
        groups = [graph.ports[name] for name in (*OUTPUTS, *PROJECTIONS, "odor_a", "odor_b")]
        self.output_indices = np.concatenate(groups)
        self.output_scales = np.array([len(group) for group in groups])
        self.output_bins = np.repeat(np.arange(len(READOUT)), self.output_scales)
        self.output_trace = np.zeros(len(READOUT))
        self.firing = np.empty(size, dtype=np.int32)
        self.tick = 0
        self.spike_total = 0
        self.plasticity = False
        self.gains = np.ones(size, dtype=np.float32)
        self.rng = np.random.default_rng(seed)
        self.raster = []

    def numpy_tick(self, due, kicks, reward):
        alive = self.until <= self.tick
        self.v += np.where(alive, (REST - self.v) * (1 - MEMBRANE_DECAY) + self.g * COUPLING, 0)
        np.multiply(self.g, SYNAPSE_DECAY, out=self.g, where=alive)
        neurons = np.flatnonzero((self.v > THRESHOLD) & alive).astype(np.int32)
        graph = self.graph
        for source in due:
            start, end = graph.offsets[source:source + 2]
            np.add.at(self.g, graph.targets[start:end], graph.weights[start:end] * self.gains[source])
        np.add.at(self.v, kicks, 68.75)
        self.v[neurons] = REST
        self.g[neurons] = 0
        self.until[neurons] = self.tick + self.refractory[neurons]
        if reward:
            self.gains[neurons] = np.clip(self.gains[neurons].astype(np.float64) + 0.002 * reward, .7, 1.3)
        return neurons

    def native_tick(self, due, kicks, reward):
        graph = self.graph
        count = self.native(
            len(self.v), self.tick, self.v, self.g, self.until, self.refractory,
            graph.offsets, graph.targets, graph.weights, self.gains, due, len(due),
            kicks, len(kicks), self.firing, 1 - MEMBRANE_DECAY, SYNAPSE_DECAY, COUPLING, reward,
        )
        return self.firing[:count].copy()

    def advance(self, rates, ticks, reward=0.0):
        # Brian's explicit input is a Poisson voltage kick after threshold calculation.
        probability = -np.expm1(-np.array([rates[name] for name in INPUTS]) * STEP_MS / 1000)
        p = probability[self.input_labels]
        graph = self.graph
        output_trace = self.output_trace
        random_draws = self.rng.random((ticks, len(p))) < p
        step = self.native_tick if self.native else self.numpy_tick
        reward = reward if self.plasticity else 0.
        count = 0
        samples = []
        for activated in random_draws:
            slot = self.tick % DELAY
            neurons = step(self.pending[slot], self.inputs[activated], reward)
            self.pending[slot] = neurons
            output_trace *= EVENT_DECAY
            if len(neurons):
                positions = np.searchsorted(neurons, self.output_indices).clip(max=len(neurons) - 1)
                fired = neurons[positions] == self.output_indices
                output_trace += np.bincount(self.output_bins, fired, minlength=len(READOUT))
                samples.append((self.tick, neurons[:24]))
            count += len(neurons)
            self.tick += 1
        remaining = 160
        latest = []
        for tick, neurons in reversed(samples):
            batch = neurons[-remaining:]
            latest.extend((tick, str(graph.roots[i])) for i in reversed(batch))
            remaining -= len(batch)
            if not remaining:
                break
        self.raster = (self.raster[-remaining:] if remaining else []) + latest[::-1]
        self.spike_total += count
        rates = output_trace * (1000 / 160) / self.output_scales
        return dict(zip(READOUT, map(float, rates))), count
