import csv
import io
import os
from pathlib import Path

import numpy as np
import pytest

from alife.brain import Brain, DELAY
from alife.connectome import INPUTS, OUTPUTS, PROJECTIONS, Connectome, load
from alife.learning import Conditioning, ODORS, PROBE_END, REWARD_END, features, response
from alife.native import tick_native
from alife.world import World


@pytest.fixture
def mini_graph():
    # Test fixture only. Application startup always requires the verified FlyWire files.
    ports = {name: np.array([i], dtype=np.int32) for i, name in enumerate((*INPUTS, *OUTPUTS, *PROJECTIONS))}
    return Connectome(np.arange(len(ports)) + 720575940600000000,
                      np.array([0] + [1] * len(ports), dtype=np.int32), ports["feed"],
                      np.array([95.], dtype=np.float32), ports)


def zero_rates():
    return dict.fromkeys(INPUTS, 0)


def test_silence_and_delayed_measured_readout(mini_graph):
    brain = Brain(mini_graph)
    silent, count = brain.advance(zero_rates(), 100)
    assert not count and not any(silent.values())
    brain.v[0] = 0
    before, count = brain.advance(zero_rates(), DELAY)
    assert before["feed"] == 0 and count == 1
    after, count = brain.advance(zero_rates(), 100)
    assert after["feed"] > 0 and count == 1


def test_reward_rule_is_optional_and_private(mini_graph):
    control, experiment = Brain(mini_graph), Brain(mini_graph)
    experiment.plasticity = True
    for brain in (control, experiment):
        brain.v[0] = 0
        brain.advance(zero_rates(), 1, reward=1.)
    assert control.gains[0] == 1.
    assert experiment.gains[0] > 1.
    np.testing.assert_array_equal(mini_graph.weights, [95.])


@pytest.mark.skipif(tick_native is None, reason="Native kernel was not built")
def test_native_matches_reference(mini_graph):
    native, reference = Brain(mini_graph, seed=7), Brain(mini_graph, seed=7, native=False)
    native.plasticity = reference.plasticity = True
    rates = zero_rates() | {"sugar": 170., "touch": 90.}
    for _ in range(10):
        assert native.advance(rates, 100, .4) == reference.advance(rates, 100, .4)
        for key in ("g", "v", "until", "gains"):
            np.testing.assert_allclose(getattr(native, key), getattr(reference, key), atol=1e-6)


@pytest.mark.parametrize("rewarded", [0, 1])
def test_differential_learning_without_reward_during_probes(rewarded):
    trial = Conditioning(rewarded)
    weights = [0., 0.]
    while trial.active:
        phase = trial.summary()["phase"]
        odor = trial.summary()["odor"]
        stimuli = trial.stimuli(zero_rates())
        assert bool(stimuli["sugar"]) == (
            phase == "training" and odor == "AB"[rewarded] and PROBE_END <= trial.step < REWARD_END
        )
        output = {"orn_a": 60. * bool(stimuli[ODORS[0]]), "orn_b": 60. * bool(stimuli[ODORS[1]]), "feed": 0.}
        trial.observe(output, weights)
    stats = trial.summary()
    assert stats["baseline_a"] == stats["baseline_b"] == 0.
    paired, unpaired = "ab"[rewarded], "ba"[rewarded]
    assert stats[f"test_{paired}"] > stats[f"test_{unpaired}"] + .5
    assert response(weights, (0., 0.)) == 0.


def test_learning_state_survives_checkpoint(mini_graph, tmp_path):
    world = World(mini_graph)
    slot = world.spawn("fly")
    world.action({"action":"condition", "slot":slot, "odor":"B"})
    world.advance()
    world.organisms[slot].memory[:] = [.2, .4]
    checkpoint = tmp_path / "learn.json.gz"
    world.save(checkpoint)
    restored = World.restore(mini_graph, checkpoint)
    animal = restored.organisms[slot]
    assert animal.memory == [.2, .4]
    assert animal.conditioning.step == 1
    assert animal.conditioning.rewarded == 1
    assert not restored.running


def test_both_bodies_snapshot_replay_and_csv(mini_graph, tmp_path):
    world = World(mini_graph)
    fly = world.organisms[world.spawn("fly", 1.3, .7)]
    human = world.organisms[world.spawn("humanoid", 3, 0)]
    assert fly.brain.graph is human.brain.graph
    assert not np.shares_memory(fly.brain.v, human.brain.v)
    for _ in range(10):
        world.advance()
    assert {row["body"] for row in csv.DictReader(io.StringIO(world.export()))} == {"fly", "humanoid"}
    checkpoint = tmp_path / "checkpoint.json.gz"
    world.running = True
    world.save(checkpoint)
    restored = World.restore(mini_graph, checkpoint)
    assert restored.steps == world.steps
    assert not restored.running
    for _ in range(10):
        world.advance()
        restored.advance()
    assert restored.export() == world.export()
    np.testing.assert_array_equal(restored.physics.data.qpos, world.physics.data.qpos)
    np.testing.assert_array_equal(restored.organisms[fly.slot].brain.v, fly.brain.v)


def test_environment_interaction_and_physics(mini_graph):
    world = World(mini_graph)
    fly = world.organisms[world.spawn("fly", 0, 0)]
    world.action({"action":"touch", "slot":fly.slot})
    world.action({"action":"food", "x":0., "y":0.})
    world.action({"action":"move", "index":0, "x":-3, "y":-4})
    assert tuple(world.physics.obstacle_positions()[0]) == (-3, -4)
    world.advance()
    assert fly.inputs["touch"] > 0 and fly.inputs["sugar"] > 0
    assert all(geom["owner"] != "humanoid-1" for geom in world.physics.geometry())
    world.action({"action":"player", "x":0, "y":4})
    world.action({"action":"walk", "x":1, "y":0})
    for _ in range(10):
        world.advance()
    assert world.physics.state("player")[0][0] > .01
    assert world.physics.state(fly.name)[0][0] == 0.
    assert any(contact.geom[0] == 0 for contact in world.physics.data.contact)


def test_real_flywire_circuits():
    source = os.getenv("ALIFE_TEST_DATA")
    if source is None:
        pytest.skip("Set ALIFE_TEST_DATA to the verified FlyWire data directory")
    graph = load(Path(source))
    assert len(graph.roots) == 138639
    assert len(graph.targets) == 15091983
    world = World(graph)
    fly = world.organisms[world.spawn("fly", 0, 0)]
    human = world.organisms[world.spawn("humanoid", 3, 3)]
    world.action({"action":"loom", "slot":fly.slot})
    world.action({"action":"taste", "slot":human.slot})
    peaks = {"feed":0., "escape":0.}
    for _ in range(60):
        world.advance()
        peaks["escape"] = max(peaks["escape"], fly.outputs["escape"])
        peaks["feed"] = max(peaks["feed"], human.outputs["feed"])
    assert peaks["feed"] > 0 and peaks["escape"] > 0
    assert fly.distance > .01
    assert human.distance < .001

    for paired, odor in enumerate(ODORS):
        brain = Brain(graph, seed=4070)
        measured, _ = brain.advance(zero_rates() | {odor:140.}, 2400)
        pattern = features(measured)
        assert pattern[paired] > .5 and pattern[1 - paired] == 0.
        assert measured["dm1"] > 0. or measured["dm2"] > 0.
