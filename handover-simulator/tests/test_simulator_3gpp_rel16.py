import pandas as pd
import pytest

from conftest import make_context
from test_simulator_3gpp import make_gnb_trace
from handover_sim.algorithms import cho


def run_cho(dataframes, times, bands, **kw):
    params = dict(user=0, simDataframes=[dataframes], intervals=times, Hys=1, A3Offset=1,
                  NrMeasureInt=0.1, interval=0.1, DECISION_PARAMETER="Rsrp", TTT=0.1,
                  penalty_time=0.05, bands=bands, packetSize=100, penalty_dict={"Latency": 0.02})
    params.update(kw)
    return cho.simulate_user(**params)


def test_cho_can_hand_over_more_than_once():
    times = [round(0.1 * i, 2) for i in range(30)]
    dataframes = [
        make_gnb_trace(times, rsrp_values=[-70] * 10 + [-90] * 10 + [-50] * 10),
        make_gnb_trace(times, rsrp_values=[-90] * 3 + [-60] * 17 + [-90] * 10),
    ]
    result = run_cho(dataframes, times, ["FR1", "FR1"])
    connected_gnbs = [r["GNodeB"] for r in result]
    assert 1 in connected_gnbs[5:20]
    assert connected_gnbs[-1] == 0
    assert result[-1]["Handovers"] == 2


def test_cho_fr2_candidate_waits_twice_the_ttt_by_default():
    # Same signals, the target is FR1 in one run and FR2 in the other. The paper (Table 6) uses
    # tttFR2 = 200 ms = 2 x ttt and hysFR2 = 6 dB, so the FR2 handover happens later.
    times = [round(0.1 * i, 2) for i in range(20)]
    dataframes = [
        make_gnb_trace(times, rsrp_values=[-80] * 20),
        make_gnb_trace(times, rsrp_values=[-100] * 3 + [-60] * 17),
    ]
    fr1 = [r["GNodeB"] for r in run_cho(dataframes, times, ["FR1", "FR1"])]
    fr2 = [r["GNodeB"] for r in run_cho(dataframes, times, ["FR1", "FR2"])]
    assert fr2.index(1) - fr1.index(1) == 1  # one extra 100 ms measurement interval


def test_cho_decider_defaults_match_table_6(scenario):
    ctx = make_context("unused", scenario, [[None, None]], [0.0], Hys=5, TTT=0.1, bands=["FR1", "FR2"])
    decider = cho.make_decider(ctx, 0)
    assert (decider.Hys_FR2, decider.TTT_FR2) == (6.0, pytest.approx(0.2))
