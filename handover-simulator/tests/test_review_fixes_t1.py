import numpy as np
import pandas as pd
import pytest
from handover_sim.network.capacity import get_datarate
from handover_sim.network import occupation
from handover_sim.engine import results
from handover_sim.network import scoring



def ue_row(gnb, throughput, packets=1000, bytes_per_packet=1028, latency=0.01, lost=0):
    return {
        "GNodeB": gnb, "Throughput": throughput, "Latency": latency, "Jitter": 0.001,
        "RxPacketsDiff": packets, "RxBytesDiff": packets * bytes_per_packet,
        "TxPacketsDiff": packets, "TxBytesDiff": packets * bytes_per_packet,
        "LostPackets": lost,
    }


# S3
def test_s3_ue_latency_uses_gnb_capacity_and_is_not_nan_without_traffic(scenario):
    capacity = get_datarate(scenario["bands"][0]["GNB_Bandwidth_Hz"])
    ue_data = pd.DataFrame([ue_row(0, 0.0, packets=0)])
    gnb = pd.DataFrame([{"Occupation": 0.5, "GnbCapacity": capacity}])
    result = results.simulate_user_restricted([ue_data], [gnb], 0, [0], 1000)
    expected = occupation.calculate_system_waiting_time(capacity, 0.5, 1000)
    assert not np.isnan(result.iloc[0]["SimLatency"])
    assert result.iloc[0]["SimLatency"] == pytest.approx(expected)


# S4
def test_s4_losses_counted_once_and_acc_includes_current_interval(scenario):
    capacity = get_datarate(scenario["bands"][0]["GNB_Bandwidth_Hz"])
    n = 5
    # each UE offers 2x the capacity / 5 * ... total offered = 1.25 x capacity -> loss share 0.2
    per_ue = capacity * 1.25 / n
    ues = [pd.DataFrame([ue_row(0, per_ue, packets=1000) for _ in range(3)]) for _ in range(n)]
    res = pd.DataFrame(results.simulate_gnb(0, [0, 1, 2], n, ues, scenario, 1000))
    assert (res["LostPackets"] == 1000).all()  # 5000 packets * (1 - 1/1.25), once
    assert res["PLostPackets"].iloc[0] == pytest.approx(0.2)
    assert (res["RxPacketsDiff"] == 4000).all()
    assert list(res["RxPacketsAcc"]) == [4000, 8000, 12000]
    assert (res["RxPacketsAcc"] >= 0).all()
    assert scoring.calculate_algorithm_score(res) == pytest.approx(res["RxBytesDiff"].sum() / 1e6)


# S10
def test_s10_byte_losses_use_bytes_per_packet_of_the_interval():
    row = pd.Series(ue_row(0, 1e6, packets=1000, bytes_per_packet=1028))
    out = occupation.apply_channel_simulation(row, 1.25, 1e6, 1000)
    lost = 200
    assert out["RxPacketsDiff"] == 800
    assert out["RxBytesDiff"] == pytest.approx(800 * 1028)
    assert lost == out["LostPackets"]


def test_s10_falls_back_to_packet_size_without_packets():
    row = pd.Series(ue_row(0, 1e6, packets=0))
    out = occupation.apply_channel_simulation(row, 1.25, 1e6, 1000)
    assert out["RxBytesDiff"] == 0


# S7 helper and latency fixes
def test_s7_connected_ues_without_traffic_give_zero_latency(scenario):
    ues = [pd.DataFrame([ue_row(0, 0.0, packets=0)])]
    res = results.simulate_gnb(0, [0], 1, ues, scenario, 1000)
    assert res[0]["ChannelDelay"] == 0
    assert not np.isnan(res[0]["Latency"])


def test_s7_channel_delay_is_the_weighted_mean_not_divided_by_ues(scenario):
    ues = [pd.DataFrame([ue_row(0, 1e6, latency=0.02)]), pd.DataFrame([ue_row(0, 1e6, latency=0.02)])]
    res = results.simulate_gnb(0, [0], 2, ues, scenario, 1000)
    assert res[0]["ChannelDelay"] == pytest.approx(0.02)


def test_s7_aggregate_scenario():
    def gnb(thr, lat, jit, occ, plost, ues):
        return pd.DataFrame({
            "Time": [0.0, 0.1], "Throughput": [thr, 0.0], "TxPacketsAcc": [1, 2], "TxBytesAcc": [10, 20],
            "TxBytesDiff": [10, 0], "TxPacketsDiff": [1, 0], "Latency": [lat, 0.0], "Jitter": [jit, 0.0],
            "RxPacketsAcc": [1, 2], "RxBytesAcc": [10, 20], "RxBytesDiff": [10, 0], "RxPacketsDiff": [1, 0],
            "LostPackets": [1, 0], "ConnectedUEs": [ues, 0], "Occupation": [occ, 0.0],
            "PLostPackets": [plost, 0.0],
        })
    out = results.aggregate_scenario([gnb(100.0, 0.01, 0.1, 0.2, 0.1, 2),
                                               gnb(300.0, 0.05, 0.3, 0.4, 0.3, 1)], 2)
    first, second = out.iloc[0], out.iloc[1]
    assert first["Throughput"] == 400
    assert first["Latency"] == pytest.approx((100 * 0.01 + 300 * 0.05) / 400)
    assert first["Jitter"] == pytest.approx((100 * 0.1 + 300 * 0.3) / 400)
    assert first["Occupation"] == pytest.approx(0.3)
    assert first["PLostPackets"] == pytest.approx(0.2)
    assert first["ConnectedUEs"] == 3
    assert first["MeanThroughput"] == 200
    assert second["Latency"] == 0 and second["Jitter"] == 0
    assert not out.isna().any().any()


# S13
def test_s13_bw_max_is_2_ghz():
    assert scoring.BW_MAX == 2.0e9
