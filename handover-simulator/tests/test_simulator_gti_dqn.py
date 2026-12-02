import pandas as pd
import pytest

from handover_sim.algorithms.ddqn.simulate import weighted_avg


def test_weighted_avg_computes_scalar_weighted_average():
    df = pd.DataFrame({"value": [10.0, 20.0], "weight": [1.0, 3.0]})
    result = weighted_avg(df, "value", "weight")
    expected = (10.0 * 1.0 + 20.0 * 3.0) / (1.0 + 3.0)
    assert result == pytest.approx(expected)


def test_weighted_avg_equal_weights_matches_plain_mean():
    df = pd.DataFrame({"value": [10.0, 20.0, 30.0], "weight": [1.0, 1.0, 1.0]})
    result = weighted_avg(df, "value", "weight")
    assert result == pytest.approx(df["value"].mean())


def test_weighted_avg_zero_total_weight_yields_nan():
    df = pd.DataFrame({"value": [10.0, -10.0], "weight": [0.0, 0.0]})
    result = weighted_avg(df, "value", "weight")
    assert pd.isna(result)


import os
import numpy as np

from conftest import make_full_trace, make_context
from handover_sim.algorithms.ddqn import simulate as ddqn
from handover_sim.engine import results


def synthetic_run(n=300):
    rng = np.random.default_rng(0)
    sim = []
    for ue in range(3):
        sim.append([make_full_trace(n, rng.uniform(1e6, 6e7, n), rng.uniform(-110, -60, n)) for _ in range(2)])
    return sim, sim[0][0]["Time"].unique()


def simulate_and_write(folder, scenario, sim, intervals, **kwargs):
    traces = ddqn.simulate_gti_dqn_handover(
        3, False, str(folder), 2, 0.1, sim, intervals, scenario, 1000, {"Latency": 0.02}, 0.1, **kwargs)
    ctx = make_context(folder, scenario, sim, intervals, packetSize=1000, penalty_dict={"Latency": 0.02})
    results.write_results(ctx, "DDQN", traces)


def run_ddqn(folder, scenario, seed, weights_dir=None):
    sim, intervals = synthetic_run()
    simulate_and_write(folder, scenario, sim, intervals, seed=seed, weights_dir=weights_dir)
    out = os.path.join(folder, "results", "DDQN")
    return {f: open(os.path.join(out, f), "rb").read()
            for f in ["scenario.csv", "ue-ideal/UE-0.csv", "ue-restricted/UE-2.csv", "gnb/GNB-1.csv"]}


def test_ddqn_training_and_evaluation_are_reproducible(tmp_path, scenario, monkeypatch):
    monkeypatch.setattr(ddqn, "TRAIN_EPISODES", 3)
    monkeypatch.setattr(ddqn, "TRAIN_STRIDE", 2)
    a = run_ddqn(tmp_path / "a", scenario, seed=1)
    b = run_ddqn(tmp_path / "b", scenario, seed=1)
    c = run_ddqn(tmp_path / "c", scenario, seed=2)
    assert a == b
    assert a != c
    rewards = os.path.join(tmp_path, "a", "results", "DDQN", "train_results", "rewards.csv")
    assert len(open(rewards).read().splitlines()) == 4  # header + 3 episodes


def test_ddqn_clones_trained_agents_for_extra_ues(tmp_path, scenario, monkeypatch):
    # weights of 2 trained agents, 3 UEs: UE 2 gets a copy of agent 0
    sim, _ = synthetic_run()
    agents = ddqn.train_ddqn_agents(2, 2, 0.1, sim[:2], sim[0][0]["Time"].unique(), scenario,
                                                 1000, {"Latency": 0.02}, 0.1, 5, tmp_path, episodes=1, stride=10)
    loaded = ddqn.load_ddqn_agents(3, 2, 5, tmp_path, seed=5)
    for x, y in zip(loaded[2].policy_net.weights, agents[0].policy_net.weights):
        np.testing.assert_array_equal(x, y)
    assert loaded[2].epsilon == ddqn.EVAL_EPSILON


def test_agent_seed_run_1_keeps_the_original_stream_and_other_runs_differ():
    assert ddqn.agent_seed(1234, 3, 1) == [1234, 1, 3]
    assert ddqn.agent_seed(1234, 3, 1, run=1) == [1234, 1, 3]
    assert ddqn.agent_seed(1234, 3, 1, run=2) != ddqn.agent_seed(1234, 3, 1, run=3)


def test_ddqn_runs_are_independent_repetitions(tmp_path, scenario, monkeypatch):
    monkeypatch.setattr(ddqn, "TRAIN_EPISODES", 2)
    monkeypatch.setattr(ddqn, "TRAIN_STRIDE", 2)
    sim, intervals = synthetic_run()
    out = {}
    for name, run in [("r1", 1), ("r1b", 1), ("r2", 2)]:
        simulate_and_write(tmp_path / name, scenario, sim, intervals, seed=1, run=run)
        out[name] = open(tmp_path / name / "results" / "DDQN" / "scenario.csv", "rb").read()
    assert out["r1"] == out["r1b"]
    assert out["r1"] != out["r2"]


def count_eval_replays(tmp_path, scenario, monkeypatch, **kwargs):
    sim, intervals = synthetic_run()
    weights = tmp_path / "w"
    ddqn.train_ddqn_agents(3, 2, 0.1, sim, intervals, scenario, 1000, {"Latency": 0.02}, 0.1, 5,
                                        weights, episodes=1, stride=10)
    calls = []
    monkeypatch.setattr(ddqn.DQNAgent, "replay", lambda self, n: calls.append(n))
    ddqn.simulate_gti_dqn_handover(3, False, str(tmp_path / "out"), 2, 0.1, sim, intervals, scenario,
                                                1000, {"Latency": 0.02}, 0.1, seed=5, weights_dir=str(weights),
                                                **kwargs)
    return len(calls)


def test_online_learning_replays_every_100_intervals_by_default(tmp_path, scenario, monkeypatch):
    # 300 intervals, memory > 100 entries from interval 100 on: replays at intervals 100 and 200
    assert count_eval_replays(tmp_path, scenario, monkeypatch) == 3 * 2


def test_online_replay_every_sets_the_online_replay_period(tmp_path, scenario, monkeypatch):
    # intervals 100, 110, ..., 290: 20 replays per UE
    assert count_eval_replays(tmp_path, scenario, monkeypatch, online_replay_every=10) == 3 * 20


def test_online_replay_every_zero_freezes_the_agents(tmp_path, scenario, monkeypatch):
    assert count_eval_replays(tmp_path, scenario, monkeypatch, online_replay_every=0) == 0
