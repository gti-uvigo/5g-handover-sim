import os

import pandas as pd
import pytest

from conftest import make_context, make_full_trace
from test_simulator_3gpp import make_gnb_trace
from handover_sim.algorithms import a3 as a3_module
from handover_sim.algorithms import cho as cho_module
from handover_sim.engine import results
from handover_sim.algorithms import sbgh

PENALTY = {"Latency": 0.020}


def a3(dataframes, times, **kw):
    params = dict(user=0, simDataframes=[dataframes], intervals=times, Hys=1, A3Offset=1,
                  NrMeasureInt=0.1, interval=0.1, DECISION_PARAMETER="Rsrp", TTT=0.1,
                  penalty_time=0.1, packetSize=100, penalty_dict=PENALTY)
    params.update(kw)
    return a3_module.simulate_user(**params)


def cho(dataframes, times, bands=("FR1", "FR1"), **kw):
    params = dict(user=0, simDataframes=[dataframes], intervals=times, Hys=1, A3Offset=1,
                  NrMeasureInt=0.1, interval=0.1, DECISION_PARAMETER="Rsrp", TTT=0.1,
                  penalty_time=0.1, bands=list(bands), packetSize=100, penalty_dict=PENALTY)
    params.update(kw)
    return cho_module.simulate_user(**params)


def first_on_target(result):
    return [r["GNodeB"] for r in result].index(1)


def event_traces(n=10, start=3):
    # gNB1 is stronger than gNB0 by more than offset + hysteresis from interval `start` on
    times = [round(0.1 * i, 2) for i in range(n)]
    return times, [make_gnb_trace(times, [-70] * n),
                   make_gnb_trace(times, [-90] * start + [-50] * (n - start))]


def run_pool(module, name, tmp_path, scenario, dataframes, times, **kw):
    ctx = make_context(tmp_path, scenario, [dataframes], times, Hys=1, A3Offset=1, packetSize=100,
                       penalty_dict=PENALTY, workers=1, **kw)
    results.write_results(ctx, name, module.simulate(ctx))


def latencies(path):
    return pd.read_csv(path)["Latency"].tolist()


# S1
def test_s1_a3_pool_forwards_penalty(tmp_path, scenario):
    times, dfs = event_traces()
    run_pool(a3_module, "3GPP_A3", tmp_path, scenario, dfs, times)
    lat = latencies(tmp_path / "results" / "3GPP_A3" / "ue-ideal" / "UE-0.csv")
    assert lat[5] == pytest.approx(0.03)
    assert lat[4] == pytest.approx(0.01) and lat[6] == pytest.approx(0.01)


def test_s1_cho_pool_forwards_penalty(tmp_path, scenario):
    times, dfs = event_traces()
    run_pool(cho_module, "3GPP_REL16_CHO", tmp_path, scenario, dfs, times,
             bands=["FR1", "FR1"])
    lat = latencies(tmp_path / "results" / "3GPP_REL16_CHO" / "ue-ideal" / "UE-0.csv")
    # CHO hands over at 7 (preparation TTT, then execution TTT)
    assert lat[7] == pytest.approx(0.03)
    assert lat[6] == pytest.approx(0.01) and lat[8] == pytest.approx(0.01)


def sbgh_traces(n=103, switch=100):
    # gNB0 is better until `switch`, then gNB1; handovers are only evaluated at interval 100
    return [[make_full_trace(n, [1e6] * n, [-70] * switch + [-100] * (n - switch)),
             make_full_trace(n, [1e6] * n, [-100] * switch + [-70] * (n - switch))]]


def run_sbgh(scenario, delay):
    # the delayed variant decides on the data of the previous interval
    sim = sbgh_traces(switch=100 - delay)
    results = sbgh.simulate_sbgh_users(
        1, sim, sim[0][0]["Time"].unique(), 0.1, scenario, 5000.0, 1000.0, delay=delay,
        penalty_dict=PENALTY, penalty_time=0.1)
    return results[0]


def test_s1_sbgh_penalty_after_handover(scenario):
    res = run_sbgh(scenario, 0)
    assert list(res["GNodeB"].iloc[[99, 100]]) == [0, 1]  # the premise: a handover at 100
    lat = res["Latency"].tolist()
    assert lat[100] == pytest.approx(0.03)
    assert lat[101] == pytest.approx(0.01)


# S5
@pytest.mark.parametrize("ttt,expected", [(0.0, 4), (0.1, 5), (0.2, 6)])
def test_s5_a3_ttt_timing(ttt, expected):
    times, dfs = event_traces()
    assert first_on_target(a3(dfs, times, TTT=ttt)) == expected


# CHO: preparation TTT, then the execution TTT from the next measurement
@pytest.mark.parametrize("ttt,expected", [(0.0, 5), (0.1, 7), (0.2, 9)])
def test_s5_cho_ttt_timing(ttt, expected):
    times, dfs = event_traces()
    assert first_on_target(cho(dfs, times, TTT=ttt)) == expected


def test_s5_cho_fr2_execution_uses_double_ttt():
    times, dfs = event_traces()
    # prepared at 4 with the baseline TTT, FR2 execution TTT 200 ms from 5 -> decision at 7
    assert first_on_target(cho(dfs, times, bands=("FR1", "FR2"))) == 8


def test_s5_condition_that_stops_holding_resets_the_timer():
    times = [round(0.1 * i, 2) for i in range(12)]
    dfs = [make_gnb_trace(times, [-70] * 12),
           make_gnb_trace(times, [-90] * 3 + [-50] + [-90] + [-50] * 7)]
    # one measurement above, one below, then above again: TTT 200 ms restarts at 5
    assert first_on_target(a3(dfs, times, TTT=0.2)) == 8
    # CHO: prepared at 7, execution TTT 200 ms from 8 -> decision at 10
    assert first_on_target(cho(dfs, times, TTT=0.2)) == 11


# S7
def read_scenario(path):
    return pd.read_csv(path / "scenario.csv", index_col="Time")


def test_s7_a3_and_cho_scenario_use_aggregate_scenario(tmp_path, scenario):
    times, dfs = event_traces()
    for module, name, kw in ((a3_module, "3GPP_A3", {}),
                             (cho_module, "3GPP_REL16_CHO", {"bands": ["FR1", "FR1"]})):
        run_pool(module, name, tmp_path, scenario, dfs, times, **kw)
        folder = tmp_path / "results" / name
        gnbs = [pd.read_csv(folder / "gnb" / f"GNB-{g}.csv") for g in range(2)]
        expected = results.aggregate_scenario(gnbs, 2)
        pd.testing.assert_frame_equal(read_scenario(folder), expected, check_exact=False)


def test_s7_sbgh_scenario_use_aggregate_scenario(tmp_path, scenario):
    sim = sbgh_traces()
    times = sim[0][0]["Time"].unique()
    ctx = make_context(tmp_path, scenario, sim, times, packetSize=1000, penalty_dict=PENALTY)
    for simulate, name in ((sbgh.simulate_sbgh, "SBGH"),
                           (sbgh.simulate_ideal_sbgh, "ideal-SBGH")):
        results.write_results(ctx, name, simulate(ctx))
        folder = tmp_path / "results" / name
        gnbs = [pd.read_csv(folder / "gnb" / f"GNB-{g}.csv") for g in range(2)]
        expected = results.aggregate_scenario(gnbs, 2)
        pd.testing.assert_frame_equal(read_scenario(folder), expected, check_exact=False)
        assert os.path.getsize(folder / "scenario-score.txt") > 0


# S8
@pytest.mark.parametrize("delay", [0, 1])
def test_s8_sbgh_handovers_is_a_running_count(scenario, delay):
    res = run_sbgh(scenario, delay)
    handovers = res["Handovers"].tolist()
    assert handovers[:100] == [0] * 100
    assert handovers[-1] == 1
    assert handovers == sorted(handovers)


# S12
def test_s12_a3_and_cho_attach_in_interval_zero_to_the_strongest():
    times = [round(0.1 * i, 2) for i in range(4)]
    dfs = [make_gnb_trace(times, [-90] * 4), make_gnb_trace(times, [-60] * 4)]
    for fn in (a3, cho):
        res = fn(dfs, times)
        assert res[0]["GNodeB"] == 1
        assert res[0]["Throughput"] > 0
        assert res[0]["Latency"] == pytest.approx(0.01)  # no penalty
        assert all(r["Handovers"] == 0 for r in res)
