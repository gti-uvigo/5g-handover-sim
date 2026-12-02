"""End-to-end run of every algorithm through the CLI (python -m handover_sim) on a synthetic trace.

Synthetic scenario: 4 UEs, 4 gNBs in two bands (FR1 at 3.5 GHz, FR2 at 28 GHz), 700 intervals of 0.1 s
with crossing RSRP curves (handovers), throughputs that saturate some gNBs and noise from a fixed seed.
"""
import json
import runpy
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from conftest import make_full_trace

ALGORITHMS = ["3GPP_A3", "3GPP_REL16_CHO", "SBGH", "ideal-SBGH", "DDQN"]
N_UES, N_GNBS, N = 4, 4, 700

SC = """!-400 400 -200 200
*0 3.5e9 20e6 100e6
*1 28e9 50e6 400e6
0 -300 0 10.0 0 43.0 I
1 300 0 10.0 0 43.0 I
2 -100 50 10.0 1 30.0 I
3 100 50 10.0 1 30.0 I
"""

PARAMS = {"debug": 0, "simTime": N * 0.1, "max_packets": 0, "seed": 1, "nUEs": N_UES, "interval": 0.1,
          "errorModel": "x", "tolerance": 1, "Hys": 2.0, "NrMeasureInt": 0.1, "A3Offset": 1.0,
          "bitRate": 1, "speed": 1, "trayectoryTime": 1, "packetSize": 1000, "timeToTrigger": 0.2}


def write_trace(root):
    rng = np.random.default_rng(42)
    t = np.arange(N)
    for ue in range(N_UES):
        for gnb in range(N_GNBS):
            phase = 2 * np.pi * (gnb / N_GNBS + ue / (2 * N_UES))
            rsrp = -90 + 15 * np.sin(2 * np.pi * t / 120 + phase) + rng.normal(0, 1.5, N)
            throughput = np.clip(3e7 + 1.5e7 * np.sin(2 * np.pi * t / 80 + phase) + rng.normal(0, 3e6, N), 1e6, None)
            if gnb >= 2:
                throughput = throughput * 4
            df = make_full_trace(N, throughput, rsrp)
            df["LatencySum"] = 0.01 + 0.005 * rng.random(N)
            df["JitterSum"] = 0.001 + 0.0005 * rng.random(N)
            df["LostPackets"] = np.cumsum(rng.integers(0, 3, N))
            df["UE Position"] = [f"({ue * 10 + i % 7},{i % 5})" for i in range(N)]
            d = root / str(ue) / str(gnb)
            d.mkdir(parents=True)
            df.drop(columns=[c for c in df.columns if c.endswith("Diff") or c == "Throughput"]).to_csv(
                d / "traces.csv", index=False)
    (root / "parameters.json").write_text(json.dumps(PARAMS))


def run_all(tmp_path, monkeypatch):
    trace = tmp_path / "trace"
    write_trace(trace)
    sc = tmp_path / "sc.txt"
    sc.write_text(SC)
    out = tmp_path / "out"
    argv = ["main.py", "--trace", str(trace), "--sc", str(sc), "--output", str(out), "--workers", "1",
            "--algorithms", ",".join(ALGORITHMS), "--seed", "7", "--ddqn-episodes", "20"]
    monkeypatch.setattr(sys, "argv", argv)
    runpy.run_module("handover_sim", run_name="__main__")
    return out / "results"


def output_files(results):
    files = []
    for alg in ALGORITHMS:
        base = results / alg
        files.append(base / "scenario.csv")
        files += sorted((base / "gnb").glob("GNB-*.csv"))
        files += sorted((base / "ue-ideal").glob("UE-*.csv"))
        files += sorted((base / "ue-restricted").glob("UE-*.csv"))
    return [f.relative_to(results) for f in files]


@pytest.fixture(scope="module")
def results(tmp_path_factory):
    mp = pytest.MonkeyPatch()
    try:
        return run_all(tmp_path_factory.mktemp("all"), mp)
    finally:
        mp.undo()


def test_every_algorithm_writes_its_result_files(results):
    expected = []
    for alg in ALGORITHMS:
        expected.append(Path(alg) / "scenario.csv")
        expected += [Path(alg) / "gnb" / f"GNB-{j}.csv" for j in range(N_GNBS)]
        expected += [Path(alg) / "ue-ideal" / f"UE-{i}.csv" for i in range(N_UES)]
        expected += [Path(alg) / "ue-restricted" / f"UE-{i}.csv" for i in range(N_UES)]
    assert output_files(results) == expected
    for rel in expected:
        df = pd.read_csv(results / rel)
        assert len(df) == N, rel
    for alg in ALGORITHMS:
        assert (results / alg / "scenario-score.txt").read_text().isdigit()


def test_scenario_dispatches_every_algorithm_once(results):
    assert sorted(p.name for p in results.iterdir()) == sorted(ALGORITHMS)
