import json
import runpy
import sys
import types

import numpy as np
import pandas as pd
import pytest

from conftest import make_full_trace
from handover_sim.engine import event_loop, results
from handover_sim import inputs

SC = """!-400 400 -200 200
*0 3.5e9 20e6 400e6
0 0 0 3.0 0 23.0 I
1 100 0 3.0 0 23.0 I
"""


# ---- S1: penalty on the raw trace column LatencySum
def test_apply_penalty_maps_latency_to_latencysum():
    row = pd.Series({"LatencySum": 0.010, "Throughput": 1.0})
    out = event_loop.apply_penalty(row, {"Latency": 0.020}, time=1.0, interval=0.5)
    assert out["LatencySum"] == pytest.approx(0.030)


def test_apply_penalty_latencysum_partial_time():
    row = pd.Series({"LatencySum": 0.010})
    out = event_loop.apply_penalty(row, {"Latency": 0.020}, time=0.25, interval=0.5)
    assert out["LatencySum"] == pytest.approx(0.020)


def test_apply_penalty_prefers_latency_column():
    row = pd.Series({"Latency": 0.010, "LatencySum": 0.5})
    out = event_loop.apply_penalty(row, {"Latency": 0.020}, time=1.0, interval=0.5)
    assert out["Latency"] == pytest.approx(0.030)
    assert out["LatencySum"] == pytest.approx(0.5)


# ---- S2: cumulative running means -> per-interval means
def test_per_interval_mean_recovers_interval_values():
    rx = np.array([10, 30, 30, 60])
    per = np.array([1.0, 3.0, 9.9, 5.0])  # value of packets in each interval; interval 2 has none
    cum = np.cumsum(np.where(np.diff(rx, prepend=0) > 0, per * np.diff(rx, prepend=0), 0))
    df = pd.DataFrame({"RxPackets": rx, "LatencySum": cum / rx})
    out = inputs.per_interval_mean(df, "LatencySum")
    assert list(out) == pytest.approx([1.0, 3.0, 0.0, 5.0])


def test_load_dataframes_converts_latency_and_jitter(tmp_path):
    for u in range(1):
        for g in range(1):
            d = tmp_path / str(u) / str(g)
            d.mkdir(parents=True)
            pd.DataFrame({"Time": [0.1, 0.2], "RxPackets": [10, 20],
                          "LatencySum": [0.01, 0.02], "JitterSum": [0.001, 0.003]}).to_csv(d / "traces.csv", index=False)
    df = inputs.load_dataframes(str(tmp_path), 1, 1)[0][0]
    assert df["LatencySum"].tolist() == pytest.approx([0.01, 0.03])
    assert df["JitterSum"].tolist() == pytest.approx([0.001, 0.005])


# ---- S11: CLI options
def _make_trace(root, params):
    for g in range(2):
        d = root / "0" / str(g)
        d.mkdir(parents=True)
        df = make_full_trace(30, np.full(30, 1e8), np.full(30, -80.0))
        df.drop(columns=[c for c in df.columns if c.endswith("Diff") or c == "Throughput"]).to_csv(d / "traces.csv", index=False)
    (root / "parameters.json").write_text(json.dumps(params))


BASE = {"debug": 0, "simTime": 3, "max_packets": 0, "seed": 1, "nUEs": 1, "interval": 0.1,
        "errorModel": "x", "tolerance": 1, "Hys": 2.0, "NrMeasureInt": 0.2, "A3Offset": 1.0,
        "bitRate": 1, "speed": 1, "trayectoryTime": 1, "packetSize": 1000, "timeToTrigger": 0.3}


def run_main(tmp_path, monkeypatch, extra, algorithms="3GPP_A3", params=BASE):
    trace = tmp_path / "trace"
    _make_trace(trace, params)
    sc = tmp_path / "sc.txt"
    sc.write_text(SC)
    out = tmp_path / "out"
    argv = ["main.py", "--trace", str(trace), "--sc", str(sc), "--output", str(out),
            "--algorithms", algorithms, "--workers", "1"] + extra
    monkeypatch.setattr(sys, "argv", argv)
    runpy.run_module("handover_sim", run_name="__main__")
    return json.loads((out / "parameters.json").read_text())


def test_trace_uses_parameters_json_by_default(tmp_path, monkeypatch):
    p = run_main(tmp_path, monkeypatch, [])
    assert (p["Hys"], p["A3Offset"], p["NrMeasureInt"], p["timeToTrigger"]) == (2.0, 1.0, 0.2, 0.3)


def test_explicit_cli_options_win_over_parameters_json(tmp_path, monkeypatch):
    p = run_main(tmp_path, monkeypatch, ["--Hys", "7", "--A3Offset", "4", "--NrMeasureInt", "0.5", "--ttt", "0.8"])
    assert (p["Hys"], p["A3Offset"], p["NrMeasureInt"], p["timeToTrigger"]) == (7.0, 4.0, 0.5, 0.8)


def test_explicit_option_equal_to_default_still_wins(tmp_path, monkeypatch):
    p = run_main(tmp_path, monkeypatch, ["--Hys", "5"])
    assert p["Hys"] == 5.0 and p["A3Offset"] == 1.0


def test_ddqn_episodes_forwarded_without_train_only(tmp_path, monkeypatch):
    calls = {}
    stub = types.ModuleType("handover_sim.algorithms.ddqn.simulate")
    stub.simulate_gti_dqn_handover = lambda *a, **k: calls.update(k)
    stub.train_ddqn_agents = lambda *a, **k: None
    monkeypatch.setitem(sys.modules, "handover_sim.algorithms.ddqn.simulate", stub)
    monkeypatch.setattr(results, "write_results", lambda *a, **k: None)
    run_main(tmp_path, monkeypatch, ["--ddqn-episodes", "7"], algorithms="DDQN")
    assert calls["episodes"] == 7


def ddqn_kwargs(tmp_path, monkeypatch, extra):
    calls = {}
    stub = types.ModuleType("handover_sim.algorithms.ddqn.simulate")
    stub.simulate_gti_dqn_handover = lambda *a, **k: calls.update(k)
    stub.train_ddqn_agents = lambda *a, **k: None
    monkeypatch.setitem(sys.modules, "handover_sim.algorithms.ddqn.simulate", stub)
    monkeypatch.setattr(results, "write_results", lambda *a, **k: None)
    run_main(tmp_path, monkeypatch, extra, algorithms="DDQN")
    return calls


def test_ddqn_online_replay_every_defaults_to_the_paper_value(tmp_path, monkeypatch):
    assert ddqn_kwargs(tmp_path, monkeypatch, [])["online_replay_every"] == 100


def test_ddqn_online_replay_every_is_forwarded(tmp_path, monkeypatch):
    assert ddqn_kwargs(tmp_path, monkeypatch, ["--ddqn-online-replay-every", "0"])["online_replay_every"] == 0


def test_ddqn_online_replay_every_rejects_negative_values(tmp_path, monkeypatch):
    with pytest.raises(SystemExit):
        ddqn_kwargs(tmp_path, monkeypatch, ["--ddqn-online-replay-every", "-1"])
