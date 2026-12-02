"""Fixes of the 2026-12-02 code review: UEs without coverage in interval 0, results of non-admitted DDQN
UEs, SBGH penalty written into the traces, validation of --config values and of $RUN, ns-3 failures."""
import copy
import types

import pandas as pd
import pytest

from conftest import make_full_trace
from handover_sim import cli, ns3
from handover_sim.algorithms import a3, cho, sbgh
from handover_sim.algorithms.ddqn.environment import Environment
from handover_sim.engine import results

INF = float("-inf")


def no_coverage_first(n=4):
    """Two gNBs with no RSRP in interval 0 (ns-3 writes -inf before the first packet), gNB 1 strongest."""
    return [[make_full_trace(n, [1e6] * n, [INF] + [-90] * (n - 1)),
             make_full_trace(n, [2e6] * n, [INF] + [-70] * (n - 1))]]


@pytest.mark.parametrize("simulate_user", [a3.simulate_user, cho.simulate_user], ids=["A3", "CHO"])
def test_ue_without_coverage_in_interval_0_attaches_later_without_handover(simulate_user):
    sim = no_coverage_first()
    times = sim[0][0]["Time"].to_numpy()
    rows = simulate_user(user=0, simDataframes=sim, intervals=times, Hys=2, A3Offset=3, NrMeasureInt=0.1,
                         interval=0.1, DECISION_PARAMETER="Rsrp", TTT=0.1, penalty_time=0.1, packetSize=1000,
                         penalty_dict={"Latency": 0.02})
    assert rows[0]["GNodeB"] is None and rows[0]["Throughput"] == 0
    assert [r["GNodeB"] for r in rows[1:]] == [1, 1, 1]
    assert rows[-1]["Handovers"] == 0
    assert rows[1]["Latency"] == pytest.approx(0.01)  # no handover penalty on the first attachment


def test_user_restricted_treats_gnb_minus_1_as_not_connected():
    ue = pd.DataFrame([{"GNodeB": -1, "Throughput": 0.0, "Latency": 0.0, "RxPacketsDiff": 0,
                        "RxBytesDiff": 0, "LostPackets": 0}])
    gnbs = [pd.DataFrame([{"Occupation": 0.0, "GnbCapacity": 1e8}]),
            pd.DataFrame([{"Occupation": 3.0, "GnbCapacity": 1e8}])]
    row = results.simulate_user_restricted([ue], gnbs, 0, [0], 100).iloc[0]
    assert row["Latency"] == 0 and row["PLostPackets"] == 0 and row["SimLatency"] == 0


def test_ddqn_first_admission_is_not_a_handover(scenario):
    df = pd.DataFrame({"Throughput": [1e7] * 2, "Rsrp": [-70] * 2, "LatencySum": [0.01] * 2,
                       "JitterSum": [0.001] * 2, "LostPacketsDiff": [0] * 2, "Distance": [100.0] * 2,
                       "TxPacketsDiff": [10] * 2, "TxBytesDiff": [1000] * 2, "RxPacketsDiff": [10] * 2,
                       "RxBytesDiff": [1000] * 2})
    env = Environment(dataframe=[[df, df.copy()]], intervals=[0, 1], scenario=scenario, nUes=1,
                      interval_duration=0.1, packet_size=100)
    env.penalty_dict = {"Latency": 0.05}
    env.penalty_time = 0.1
    env.start_trace_recording()
    env.connections = [-1]
    env.get_internal_actions()
    env.connections = [0]
    env.get_internal_actions()
    traces = env.get_traces()[0]
    assert traces["Handovers"].tolist() == [0, 0]
    assert traces["Latency"].tolist() == pytest.approx([0.0, 0.01])


def test_sbgh_does_not_write_the_handover_penalty_into_the_traces(scenario):
    # numeric-only traces: a row taken with iloc is a view of the frame. SBGH reevaluates every
    # HANDOVER_INTERVAL (100) intervals, so the handover happens at interval 100.
    n = 102
    def trace(rsrp):
        df = make_full_trace(n, [1e6] * n, rsrp).assign(**{"UE Position": 0.0})
        return pd.DataFrame(df.to_numpy(dtype=float), columns=df.columns)  # one block
    sim = [[trace([-70] + [-100] * (n - 1)), trace([-100] + [-70] * (n - 1))]]
    before = copy.deepcopy(sim)
    rows = sbgh.simulate_sbgh_users(1, sim, sim[0][0]["Time"].unique(), 0.1, scenario, 5000.0, 1000.0, delay=0,
                                    penalty_dict={"Latency": 0.02}, penalty_time=0.1)
    assert rows[0]["Handovers"].iloc[-1] == 1  # the penalty was applied
    for got, expected in zip(sim[0], before[0]):
        pd.testing.assert_frame_equal(got, expected)


def test_config_yaml_values_are_validated_like_the_command_line(tmp_path):
    bad_algorithm = tmp_path / "a.yaml"
    bad_algorithm.write_text("algorithms: SBGH,DQN\n")
    with pytest.raises(SystemExit):
        cli.parse_args(["--config", str(bad_algorithm)])
    bad_replay = tmp_path / "r.yaml"
    bad_replay.write_text("ddqn_online_replay_every: -1\n")
    with pytest.raises(SystemExit):
        cli.parse_args(["--config", str(bad_replay)])


def test_non_integer_run_environment_variable_is_a_usage_error(monkeypatch):
    monkeypatch.setenv("RUN", "run3")
    with pytest.raises(SystemExit):
        cli.parse_args([])
    monkeypatch.setenv("RUN", "3")
    assert cli.parse_args([])[0].run == 3


def fake_paths(tmp_path, build_exit):
    script = tmp_path / "ns3"
    script.write_text(f"#!/bin/sh\nexit {build_exit}\n")
    script.chmod(0o755)
    return ns3.Ns3Paths(ns3_dir=str(tmp_path), executable=str(script), simulation_dir=str(tmp_path),
                        simulation_exec="missing", sim_src_folder="scratch/x", sim_src_main_file="scratch/x/sim.cc",
                        traces_dir=str(tmp_path))


def test_failed_ns3_build_stops_the_run(tmp_path):
    with pytest.raises(RuntimeError, match="build"):
        ns3.build_simulation(fake_paths(tmp_path, 1))
    ns3.build_simulation(fake_paths(tmp_path, 0))


OPTIONS = types.SimpleNamespace(debug=0, simTime=1)


def test_failed_ns3_run_stops_the_run(tmp_path, monkeypatch, scenario):
    def fake_run(ue, gnb, paths, options, traces_sim_folder, processes_state):
        processes_state[ue][gnb] = {"t": 0, "p": 1 if (ue, gnb) == (1, 0) else "100"}
    monkeypatch.setattr(ns3, "build_simulation", lambda paths: None)
    monkeypatch.setattr(ns3, "run_simulation", fake_run)
    with pytest.raises(RuntimeError, match=r"UE 1 gNB 0"):
        ns3.run_simulations(fake_paths(tmp_path, 0), OPTIONS, scenario, 2, 2, str(tmp_path))


def test_ns3_run_that_raises_stops_the_run(tmp_path, monkeypatch, scenario):
    def fake_run(ue, gnb, paths, options, traces_sim_folder, processes_state):
        raise FileNotFoundError("ns3.48-sim-optimized")
    monkeypatch.setattr(ns3, "build_simulation", lambda paths: None)
    monkeypatch.setattr(ns3, "run_simulation", fake_run)
    with pytest.raises(FileNotFoundError):
        ns3.run_simulations(fake_paths(tmp_path, 0), OPTIONS, scenario, 1, 1, str(tmp_path))
