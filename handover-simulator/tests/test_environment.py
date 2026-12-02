import numpy as np
import pandas as pd
import pytest

from handover_sim.algorithms.ddqn.environment import Environment


def make_gnb_df(throughput, rsrp, n_rows=2):
    return pd.DataFrame({
        "Throughput": [throughput] * n_rows,
        "Rsrp": [rsrp] * n_rows,
        "LatencySum": [0.01] * n_rows,
        "JitterSum": [0.001] * n_rows,
        "RxPackets": [10] * n_rows,
        "RxBytes": [1000] * n_rows,
        "TxPackets": [10] * n_rows,
        "TxBytes": [1000] * n_rows,
        "LostPacketsDiff": [0] * n_rows,
        "Distance": [100.0] * n_rows,
    })


def make_environment(scenario, ue_throughputs_rsrp, interval_duration=1.0, packet_size=100):
    """ue_throughputs_rsrp: list (per UE) of list (per gNB) of (throughput, rsrp) tuples."""
    dataframe = [
        [make_gnb_df(thr, rsrp) for thr, rsrp in per_gnb]
        for per_gnb in ue_throughputs_rsrp
    ]
    nUes = len(ue_throughputs_rsrp)
    return Environment(
        dataframe=dataframe, intervals=[0, 1], scenario=scenario,
        nUes=nUes, interval_duration=interval_duration, packet_size=packet_size,
    )


def test_init_sets_expected_defaults(scenario):
    env = make_environment(scenario, [[(10.0e6, -70), (0, -140)]])
    assert env.ue_actions == [-1]
    assert env.connections == [-1]
    assert env.gnb_occupation == [0, 0]
    assert env.current_interval == 0
    assert env.timer == 0


def test_get_current_interval(scenario):
    env = make_environment(scenario, [[(10.0e6, -70), (0, -140)]])
    env.current_interval = 1
    assert env.get_current_interval() == (1, 1)


def test_set_action(scenario):
    env = make_environment(scenario, [[(10.0e6, -70), (0, -140)]])
    env.set_action(0, 1)
    assert env.ue_actions[0] == 1


def test_reset_restores_initial_state(scenario):
    env = make_environment(scenario, [[(10.0e6, -70), (0, -140)]])
    env.set_action(0, 1)
    env.connections[0] = 1
    env.gnb_occupation[0] = 0.9
    env.current_interval = 1
    env.timer = 5

    env.reset()

    # interval 0: the UE attaches to the gNB with the strongest RSRP
    assert env.ue_actions == [0]
    assert env.connections == [0]
    assert env.gnb_occupation == [pytest.approx(10.0e6 / 80.0e6), 0]
    assert env.current_interval == 0
    assert env.timer == 0


def test_is_done_true_on_last_interval(scenario):
    env = make_environment(scenario, [[(10.0e6, -70), (0, -140)]])
    env.current_interval = 1  # last index of intervals=[0, 1]
    assert env.is_done() is True


def test_is_done_false_before_last_interval(scenario):
    env = make_environment(scenario, [[(10.0e6, -70), (0, -140)]])
    env.current_interval = 0
    assert env.is_done() is False


def test_calculate_datarate_occupation_sums_only_connected_ues(scenario):
    env = make_environment(scenario, [
        [(10.0e6, -70), (0, -140)],
        [(50.0e6, -70), (0, -140)],
    ])
    env.connections = [0, -1]  # only UE0 counted for gNB0
    occupation = env.calculate_datarate_occupation(0)
    gnb_capacity = 20.0e6 * 4  # GNB_Bandwidth_Hz * SPECTRAL_EFFICIENCY
    assert occupation == pytest.approx(10.0e6 / gnb_capacity)


def test_calculate_bandwidth_occupation_based_on_ue_actions(scenario):
    env = make_environment(scenario, [[(10.0e6, -70), (0, -140)]] * 3)
    env.ue_actions = [0, 0, 1]
    occupation_gnb0 = env.calculate_bandwidth_occupation(0)
    user_bw = scenario["bands"][0]["User_Bandwidth_Hz"]
    gnb_bw = scenario["bands"][0]["GNB_Bandwidth_Hz"]
    assert occupation_gnb0 == pytest.approx((2 * user_bw) / gnb_bw)


def test_calculate_bandwidth_occupation_consolidated_based_on_connections(scenario):
    env = make_environment(scenario, [[(10.0e6, -70), (0, -140)]] * 3)
    env.connections = [0, -1, -1]
    occupation_gnb0 = env.calculate_bandwidth_occupation_consolidated(0)
    user_bw = scenario["bands"][0]["User_Bandwidth_Hz"]
    gnb_bw = scenario["bands"][0]["GNB_Bandwidth_Hz"]
    assert occupation_gnb0 == pytest.approx(user_bw / gnb_bw)


@pytest.mark.parametrize("rsrp, expected", [
    (-50, 0.0), (-60, 0.25), (-70, 0.25), (-80, 0.5), (-90, 0.5), (-100, 0.75), (-110, 0.75),
    (-120, 1.0), (-130, 1.0), (float("-inf"), 1.0),
])
def test_get_observation_quantizes_rsrp_as_table_9(scenario, rsrp, expected):
    env = make_environment(scenario, [[(10.0e6, rsrp), (0, -50)]])
    assert env.get_observation(0)[0] == pytest.approx(expected)


@pytest.mark.parametrize("occupation, expected", [
    (0, 0.0), (0.3, 0.25), (0.5, 0.25), (0.6, 0.5), (0.75, 0.5), (0.9, 0.75), (1.0, 1.0), (1.7, 1.0),
])
def test_get_observation_quantizes_occupation_as_table_10(scenario, occupation, expected):
    env = make_environment(scenario, [[(10.0e6, -70), (0, -90)]])
    env.gnb_occupation = [0, occupation]
    assert env.get_observation(0)[-1] == pytest.approx(expected)


def test_get_observation_layout_has_2g_plus_1_inputs(scenario):
    # [rsrp gNB0, rsrp gNB1, serving gNB id, occupation gNB0, occupation gNB1]
    env = make_environment(scenario, [[(10.0e6, -50), (0, -90)]])
    env.connections[0] = 1
    env.gnb_occupation = [0, 0.6]
    np.testing.assert_array_equal(env.get_observation(0), np.array([0, 0.5, 1, 0, 0.5], dtype=np.float32))


def make_trace_environment(scenario, per_gnb, interval_duration=0.1):
    """Environment with full ns-3 trace columns, one UE, two intervals."""
    dataframe = [[make_gnb_df(thr, rsrp).assign(
        TxPacketsDiff=10, TxBytesDiff=1000, RxPacketsDiff=10, RxBytesDiff=1000, LostPackets=0)
        for thr, rsrp in per_gnb]]
    return Environment(dataframe=dataframe, intervals=[0, 1], scenario=scenario, nUes=1,
                       interval_duration=interval_duration, packet_size=100)


def test_traces_of_unconnected_ue_carry_no_traffic(scenario):
    # A UE that is not admitted anywhere must not get the traffic of the last gNB (index -1).
    env = make_trace_environment(scenario, [(10.0e6, -70), (60.0e6, -90)])
    env.start_trace_recording()
    env.get_internal_actions()  # connections are still [-1]
    traces = env.get_traces()
    row = traces[0].iloc[0]
    assert row["GNodeB"] == -1
    assert row["Throughput"] == 0
    assert row["RxBytesDiff"] == 0


def test_traces_apply_the_configured_handover_penalty(scenario):
    env = make_trace_environment(scenario, [(10.0e6, -70), (10.0e6, -70)])
    env.penalty_dict = {"Latency": 0.05}
    env.penalty_time = 0.1
    env.start_trace_recording()
    env.connections = [0]
    env.get_internal_actions()
    env.connections = [1]
    env.get_internal_actions()
    traces = env.get_traces()
    assert traces[0]["Latency"].tolist() == pytest.approx([0.01, 0.06])
    assert traces[0]["Handovers"].tolist() == [0, 1]


def test_step_admits_ues_sequentially_and_updates_occupation(scenario):
    env = make_environment(scenario, [
        [(10.0e6, -70), (0, -140)],
        [(50.0e6, -70), (0, -140)],
    ])
    env.ue_actions = [0, 0]

    env.step()

    gnb_capacity = 20.0e6 * 4
    assert env.connections == [0, 0]
    assert env.gnb_occupation[0] == pytest.approx((10.0e6 + 50.0e6) / gnb_capacity)
    assert env.gnb_occupation[1] == 0
    assert env.current_interval == 1
    assert env.timer == pytest.approx(1.0)


def test_step_rejects_ue_when_gnb_would_be_overloaded(scenario):
    env = make_environment(scenario, [
        [(70.0e6, -70), (0, -140)],
        [(70.0e6, -70), (0, -140)],
    ])
    env.ue_actions = [0, 0]

    env.step()

    # UE0 fits alone (70e6 / 80e6 < 0.99), but admitting UE1 on top would exceed capacity
    assert env.connections == [0, -1]


def test_get_reward_mismatch_between_action_and_connection_is_penalized(scenario):
    env = make_environment(scenario, [[(10.0e6, -70), (0, -140)]])
    env.ue_actions[0] = 0
    env.connections[0] = -1
    assert env.get_reward(0) == -1


def test_get_reward_unconnected_ue_is_penalized(scenario):
    env = make_environment(scenario, [[(10.0e6, -70), (0, -140)]])
    env.ue_actions[0] = -1
    env.connections[0] = -1
    assert env.get_reward(0) == -1


def test_get_reward_overloaded_gnb_is_penalized(scenario):
    env = make_environment(scenario, [[(10.0e6, -70), (0, -140)]])
    env.ue_actions[0] = 0
    env.connections[0] = 0
    env.gnb_occupation[0] = 1.0
    assert env.get_reward(0) == -1


def test_get_reward_scales_with_throughput(scenario):
    env = make_environment(scenario, [[(10.0e6, -70), (0, -140)]])
    env.ue_actions[0] = 0
    env.connections[0] = 0
    env.gnb_occupation[0] = 0.5
    assert env.get_reward(0) == pytest.approx(10.0e6 / 3.85e8)


def test_get_reward_degrades_when_consolidated_and_over_capacity(scenario):
    env = make_environment(scenario, [[(10.0e6, -70), (0, -140)]])
    env.consolidate_directly = True
    env.ue_actions[0] = 0
    env.connections[0] = 0
    env.gnb_occupation[0] = 2.0

    reward = env.get_reward(0)

    base_reward = 10.0e6 / 3.85e8
    expected = base_reward * (1 / 2.0)
    assert reward == pytest.approx(expected)
