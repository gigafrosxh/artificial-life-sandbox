"""Reward-conditioned readout of measured, competing olfactory activity."""

from dataclasses import dataclass, field

ODORS = ("odor_a", "odor_b")
PROBE_START, PROBE_END, REWARD_END, TRIAL_END = 12, 34, 52, 94
BASELINE = (0, 1, 1, 0)
TRAINING = (0, 1, 0, 1, 1, 0, 1, 0, 0, 1, 1, 0)
TEST = (1, 0, 0, 1, 0, 1)
SCHEDULE = [(phase, odor) for phase, odors in
            (("baseline", BASELINE), ("training", TRAINING), ("test", TEST)) for odor in odors]


def features(outputs):
    a, b = outputs.get("orn_a", 0.), outputs.get("orn_b", 0.)
    contrast = (a - b) / (20. + a + b)
    return max(0., contrast), max(0., -contrast)


def response(weights, features):
    return min(1., max(0., sum(w * x for w, x in zip(weights, features))))


@dataclass
class Conditioning:
    rewarded: int
    index: int = 0
    step: int = 0
    trials: list = field(default_factory=list)
    sum_a: float = 0.
    sum_b: float = 0.
    sum_response: float = 0.
    sum_mn9: float = 0.
    sum_dm1: float = 0.
    sum_dm2: float = 0.
    stopped: bool = False

    @property
    def active(self):
        return not self.stopped and self.index < len(SCHEDULE)

    def stimuli(self, inputs):
        phase, odor = SCHEDULE[self.index]
        inputs = dict.fromkeys(inputs, 0.)
        if self.step < PROBE_END:
            inputs[ODORS[odor]] = 140.
        if phase == "training" and odor == self.rewarded and PROBE_END <= self.step < REWARD_END:
            inputs["sugar"] = 170.
        return inputs

    def observe(self, outputs, weights):
        phase, odor = SCHEDULE[self.index]
        if PROBE_START <= self.step < PROBE_END:
            a, b = features(outputs)
            self.sum_a += a
            self.sum_b += b
            self.sum_response += response(weights, (a, b))
            self.sum_mn9 += outputs["feed"]
            self.sum_dm1 += outputs.get("dm1", 0.)
            self.sum_dm2 += outputs.get("dm2", 0.)
        self.step += 1
        if self.step < TRIAL_END:
            return
        samples = PROBE_END - PROBE_START
        pattern = (self.sum_a / samples, self.sum_b / samples)
        paired = phase == "training" and odor == self.rewarded
        prediction = response(weights, pattern)
        if phase == "training":
            error = float(paired) - prediction
            weights[:] = [min(2., max(-2., weight + .75 * error * trace))
                          for weight, trace in zip(weights, pattern)]
        self.trials.append({"trial": self.index + 1, "phase": phase, "odor": "AB"[odor],
                            "reward": int(paired), "response": self.sum_response / samples,
                            "mn9_hz": self.sum_mn9 / samples, "orn_pattern_a": pattern[0],
                            "orn_pattern_b": pattern[1], "dm1_hz": self.sum_dm1 / samples,
                            "dm2_hz": self.sum_dm2 / samples})
        self.index += 1
        self.step = 0
        self.sum_a = self.sum_b = self.sum_response = self.sum_mn9 = 0.
        self.sum_dm1 = self.sum_dm2 = 0.

    def summary(self):
        stats = {}
        for phase in ("baseline", "test"):
            for odor in "AB":
                values = [row["response"] for row in self.trials if row["phase"] == phase and row["odor"] == odor]
                stats[f"{phase}_{odor.lower()}"] = sum(values) / len(values) if values else None
        phase, odor = SCHEDULE[self.index] if self.active else ("stopped" if self.stopped else "complete", self.rewarded)
        return dict(stats, active=self.active, phase=phase, odor="AB"[odor], rewarded="AB"[self.rewarded],
                    trials=len(self.trials), total=len(SCHEDULE), progress=(self.index + self.step / TRIAL_END) / len(SCHEDULE))
