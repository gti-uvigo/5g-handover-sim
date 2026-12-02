import pandas as pd
import pytest
from handover_sim.algorithms import a3



def make_gnb_trace(times, rsrp_values, throughput=10.0e6):
    return pd.DataFrame({
        "Time": times,
        "Rsrp": rsrp_values,
        "Throughput": [throughput] * len(times),
        "TxPacketsDiff": [1] * len(times),
        "TxBytesDiff": [100] * len(times),
        "RxPacketsDiff": [1] * len(times),
        "RxBytesDiff": [100] * len(times),
        "LatencySum": [0.01] * len(times),
        "JitterSum": [0.001] * len(times),
        "LostPacketsDiff": [0] * len(times),
        "Distance": [50.0] * len(times),
        "UE Position": ["(0,0)"] * len(times),
        "System Time": times,
    })


def test_simulate_user_attaches_to_the_strongest_gnb_in_the_first_interval():
    times = [0.0, 0.1]
    dataframes = [
        make_gnb_trace(times, rsrp_values=[-70, -70]),
        make_gnb_trace(times, rsrp_values=[-90, -90]),
    ]
    simDataframes = [dataframes]

    result = a3.simulate_user(
        user=0, simDataframes=simDataframes, intervals=times,
        Hys=2, A3Offset=3, NrMeasureInt=0.1, interval=0.1,
        DECISION_PARAMETER="Rsrp", TTT=0.1, penalty_time=0.05,
        packetSize=100, penalty_dict={"Latency": 0.02},
    )

    assert result[0]["GNodeB"] == 0
    assert result[1]["GNodeB"] == 0


def test_simulate_user_stays_connected_without_a3_trigger():
    # gNB1 is close to gNB0 in strength but never crosses the A3 threshold, so no handover occurs.
    times = [0.0, 0.1, 0.2, 0.3]
    dataframes = [
        make_gnb_trace(times, rsrp_values=[-70, -70, -70, -70]),
        make_gnb_trace(times, rsrp_values=[-72, -72, -72, -72]),
    ]
    simDataframes = [dataframes]

    result = a3.simulate_user(
        user=0, simDataframes=simDataframes, intervals=times,
        Hys=2, A3Offset=3, NrMeasureInt=0.1, interval=0.1,
        DECISION_PARAMETER="Rsrp", TTT=0.1, penalty_time=0.05,
        packetSize=100, penalty_dict={"Latency": 0.02},
    )

    assert all(r["GNodeB"] == 0 for r in result[1:])
    assert all(r["Handovers"] == 0 for r in result)


def test_simulate_user_performs_handover_when_a3_condition_holds_through_ttt():
    # gNB1 briefly dips then becomes strong enough (>= connected + A3Offset + Hys) and
    # stays there through the TTT window, triggering a handover from gNB0 to gNB1.
    times = [round(0.1 * i, 2) for i in range(10)]
    dataframes = [
        make_gnb_trace(times, rsrp_values=[-70] * 10),
        make_gnb_trace(times, rsrp_values=[-90] + [-60] * 9),
    ]
    simDataframes = [dataframes]

    result = a3.simulate_user(
        user=0, simDataframes=simDataframes, intervals=times,
        Hys=1, A3Offset=1, NrMeasureInt=0.1, interval=0.1,
        DECISION_PARAMETER="Rsrp", TTT=0.1, penalty_time=0.05,
        packetSize=100, penalty_dict={"Latency": 0.02},
    )

    connected_gnbs = [r["GNodeB"] for r in result]
    assert connected_gnbs[1] == 0  # starts on gNB 0
    assert connected_gnbs[-1] == 1  # ends up handed over to gNB 1
    assert any(r["Handovers"] for r in result)


def test_simulate_user_can_hand_over_more_than_once():
    # gNB1 becomes much stronger, then gNB0 does. After the first handover penalty ends the
    # UE must be able to hand back over to gNB0 (a UE used to be stuck after one handover).
    times = [round(0.1 * i, 2) for i in range(30)]
    dataframes = [
        make_gnb_trace(times, rsrp_values=[-70] * 10 + [-90] * 10 + [-50] * 10),
        make_gnb_trace(times, rsrp_values=[-90] * 3 + [-60] * 17 + [-90] * 10),
    ]

    result = a3.simulate_user(
        user=0, simDataframes=[dataframes], intervals=times,
        Hys=1, A3Offset=1, NrMeasureInt=0.1, interval=0.1,
        DECISION_PARAMETER="Rsrp", TTT=0.1, penalty_time=0.05,
        packetSize=100, penalty_dict={"Latency": 0.02},
    )

    connected_gnbs = [r["GNodeB"] for r in result]
    assert 1 in connected_gnbs[5:20]
    assert connected_gnbs[-1] == 0
    assert result[-1]["Handovers"] == 2
