"""Incremental, event-routed Shiu LIF dynamics with private per-animal state."""

import math

import numpy as np

from .connectome import INPUTS, OUTPUTS

STEP_MS = 0.1
DELAY = 18
REFRACTORY = 22
REST = -52.0
THRESHOLD = -45.0
MEMBRANE_DECAY = math.exp(-STEP_MS / 20)
SYNAPSE_DECAY = math.exp(-STEP_MS / 5)
COUPLING = (MEMBRANE_DECAY - SYNAPSE_DECAY) / 3
EVENT_DECAY = math.exp(-STEP_MS / 160)


class Brain:
    def __init__(self, graph, seed=0):
        self.graph = graph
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
        self.output_indices = np.concatenate([graph.ports[name] for name in OUTPUTS])
        self.output_scales = np.array([len(graph.ports[name]) for name in OUTPUTS])
        self.output_bins = np.repeat(np.arange(len(OUTPUTS)), self.output_scales)
        self.output_trace = np.zeros(len(OUTPUTS))
        self.tick = 0
        self.spike_total = 0
        self.plasticity = False
        self.gains = np.ones(size, dtype=np.float32)
        self.rng = np.random.default_rng(seed)
        self.raster = []

    def advance(self, rates, ticks, reward=0.0):
        # Brian's explicit input is a Poisson voltage kick after threshold calculation.
        probability = -np.expm1(-np.array([rates[name] for name in INPUTS]) * STEP_MS / 1000)
        p = probability[self.input_labels]
        graph = self.graph
        output_trace = self.output_trace
        count = 0
        for _ in range(ticks):
            slot = self.tick % DELAY
            alive = self.until <= self.tick
            self.v += np.where(alive, (REST - self.v) * (1 - MEMBRANE_DECAY) + self.g * COUPLING, 0)
            np.multiply(self.g, SYNAPSE_DECAY, out=self.g, where=alive)
            firing = (self.v > THRESHOLD) & alive
            neurons = np.flatnonzero(firing).astype(np.int32)

            for source in self.pending[slot]:
                start, end = graph.offsets[source:source + 2]
                weights = graph.weights[start:end] * self.gains[source]
                np.add.at(self.g, graph.targets[start:end], weights)
            kicks = self.inputs[self.rng.random(len(p)) < p]
            np.add.at(self.v, kicks, 68.75)
            self.v[neurons] = REST
            self.g[neurons] = 0
            self.until[neurons] = self.tick + self.refractory[neurons]
            self.pending[slot] = neurons
            output_trace *= EVENT_DECAY
            if len(neurons):
                counts = np.bincount(self.output_bins, firing[self.output_indices], minlength=len(OUTPUTS))
                output_trace += counts
                self.raster.extend((self.tick, str(graph.roots[i])) for i in neurons[:24])
                if self.plasticity and reward:
                    self.gains[neurons] = np.clip(self.gains[neurons] + 0.002 * reward, 0.7, 1.3)
            count += len(neurons)
            self.tick += 1
        self.raster = self.raster[-160:]
        self.spike_total += count
        rates = output_trace * (1000 / 160) / self.output_scales
        return dict(zip(OUTPUTS, map(float, rates))), count
