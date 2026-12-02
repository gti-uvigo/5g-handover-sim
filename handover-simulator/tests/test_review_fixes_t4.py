import os

import pandas as pd
import pytest

from conftest import make_context, make_full_trace
from handover_sim.algorithms.ddqn.environment import Environment
from test_simulator_gti_dqn import synthetic_run
from handover_sim.algorithms.ddqn import simulate as ddqn
from handover_sim.engine import results


class FixedAgent:
    def __init__(self, action):
        self.action = action

    def act(self, observation):
        return self.action


class AlternatingAgent:
    def __init__(self):
        self.calls = 0

    def act(self, observation):
        self.calls += 1
        return self.calls % 2


def make_env(scenario, throughputs, rsrps, interval_duration=0.1):
    """throughputs[ue][gnb] and rsrps[ue][gnb] are per-interval lists."""
    sim = [[make_full_trace(len(throughputs[ue][g]), throughputs[ue][g], rsrps[ue][g])
            for g in range(2)] for ue in range(len(throughputs))]
    intervals = list(sim[0][0]["Time"])
    return Environment(sim, intervals, scenario, len(sim), interval_duration, 1000,
                       penalty_dict={"Latency": 0.02}, penalty_time=0.1)


def test_s6_ues_attach_to_strongest_rsrp_at_interval_0_and_actions_act_one_interval_later(scenario):
    env = make_env(scenario, [[[1e7] * 3, [1e7] * 3]], [[[-70] * 3, [-90] * 3]])
    env.reset()
    assert env.connections == [0]
    env.start_trace_recording()
    env.get_internal_actions()
    env.set_action(0, 1)
    env.step()
    assert env.current_interval == 1
    assert env.connections == [1]
    assert env.actions == [[0], [1]]


def test_s6_recorded_trace_has_no_handover_in_interval_0(scenario):
    env = make_env(scenario, [[[1e7] * 3, [1e7] * 3]], [[[-70] * 3, [-90] * 3]])
    ddqn.run_episode(env, [FixedAgent(1)], 1, learn=False, record=True)
    trace = env.get_traces()[0]
    assert trace["GNodeB"].tolist() == [0, 1, 1]
    assert trace["Handovers"].tolist() == [0, 1, 1]
    assert trace["Latency"].iloc[0] == pytest.approx(0.01)


def test_s6_reward_uses_occupation_of_the_interval_where_the_action_takes_effect(scenario):
    # two UEs fit gNB 0 in interval 0 (0.25) but saturate it in interval 1 (1.25)
    thr = [[[1e7, 5e7, 5e7], [0] * 3]] * 2
    env = make_env(scenario, thr, [[[-70] * 3, [-90] * 3]] * 2)
    env.reset()
    env.set_action(0, 0)
    env.set_action(1, 0)
    env.step()
    assert env.get_reward(0) == -1
    assert env.get_reward(1) == -1


def test_s12_reset_clears_penalty_timers(scenario):
    env = make_env(scenario, [[[1e7] * 3, [1e7] * 3]], [[[-70] * 3, [-90] * 3]])
    env.handover_timer = [0.5]
    env.saturationCounter = 7
    env.reset()
    assert env.handover_timer == [0]
    assert env.saturationCounter == 0


def test_s12_penalty_of_one_episode_does_not_leak_into_the_next(scenario):
    env = make_env(scenario, [[[1e7] * 3, [1e7] * 3]], [[[-70] * 3, [-90] * 3]], interval_duration=0.01)
    env.penalty_time = 10.0  # still running at the end of the episode
    ddqn.run_episode(env, [AlternatingAgent()], 1, learn=False, record=True)
    env.get_traces()
    ddqn.run_episode(env, [FixedAgent(0)], 1, learn=False, record=True)
    trace = env.get_traces()[0]
    assert trace["Latency"].tolist() == pytest.approx([0.01] * 3)


def run_ddqn(folder, scenario, **kwargs):
    sim, intervals = synthetic_run()
    traces = ddqn.simulate_gti_dqn_handover(
        3, False, str(folder), 2, 0.1, sim, intervals, scenario, 1000, {"Latency": 0.02}, 0.1, seed=1, **kwargs)
    ctx = make_context(folder, scenario, sim, intervals, packetSize=1000, penalty_dict={"Latency": 0.02})
    results.write_results(ctx, "DDQN", traces)
    return os.path.join(folder, "results", "DDQN")


def test_s11_episodes_keyword_is_forwarded_to_training(tmp_path, scenario):
    out = run_ddqn(tmp_path, scenario, episodes=1)
    rewards = open(os.path.join(out, "train_results", "rewards.csv")).read().splitlines()
    assert len(rewards) == 2  # header + 1 episode


def test_s7_scenario_csv_is_the_common_aggregate(tmp_path, scenario):
    out = run_ddqn(tmp_path, scenario, episodes=1)
    gnbs = [pd.read_csv(os.path.join(out, "gnb", f"GNB-{g}.csv")) for g in range(2)]
    expected = results.aggregate_scenario(gnbs, 2)
    got = pd.read_csv(os.path.join(out, "scenario.csv"), index_col="Time")
    pd.testing.assert_frame_equal(got, expected, check_exact=False, rtol=1e-9)
    assert os.path.exists(os.path.join(out, "scenario-score.txt"))
