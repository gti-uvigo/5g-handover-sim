"""The ns-3 scenario must configure every gNB as sc.txt says (position, band, tx power, antenna).

Runs the real ns-3 binary (only present in the Docker image) for a fraction of a second per gNB. Checks the
Distance column of traces.csv against the UE position and the sc.txt coordinates of the selected gNB, and the
GNB_CONFIG lines sim.cc prints from the installed ns-3 objects.
"""
import glob
import os
import subprocess
from concurrent.futures import ThreadPoolExecutor

import numpy as np
import pandas as pd
import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
SIM_ROOT = os.path.dirname(HERE)
SC = os.path.join(SIM_ROOT, "scenario", "sc.txt")
WP = os.path.join(SIM_ROOT, "waypoints", "wp.txt")
NS3_GLOB = os.environ.get("NS3_SIM", "/app/ns-3-dev/build/scratch/network-simulator/ns3*-sim-optimized")
BINARIES = glob.glob(NS3_GLOB)

pytestmark = pytest.mark.skipif(not BINARIES, reason=f"ns-3 binary not found ({NS3_GLOB})")


ANTENNA = {"I": "ns3::IsotropicAntennaModel", "H": "ns3::ThreeGppAntennaModel"}


def read_sc(path):
    """sc.txt gNB lines: id x y z band txPower type."""
    rows = {}
    for line in open(path):
        f = line.split()
        if len(f) == 7 and f[0].isdigit():
            rows[int(f[0])] = f
    return rows


def read_gnbs(path):
    return {g: np.array([float(v) for v in f[1:4]]) for g, f in read_sc(path).items()}


def run_gnb(gnb, out):
    path = os.path.join(out, str(gnb)) + "/"
    os.makedirs(path)
    cmd = [BINARIES[0], f"--path={path}", "--logging=False", "--simTime=0.5", f"--gnb={gnb}", f"--sc={SC}",
           "--MaxPackets=0", "--packetSize=1000", "--bitRate=380000000.0", "--seed=1234", "--int=100000",
           "--errorModel=ns3::NrEesmCcT1", "--tolerance=1", "--speed=10.0", "--trayectoryTime=5.0", f"--wp={WP}"]
    out = subprocess.run(cmd, check=True, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True).stdout
    return pd.read_csv(path + "traces.csv"), out


def parse_gnb_config(stdout):
    """GNB_CONFIG id=<sc id> band=<band id> pos=x:y:z txPower=<dBm> antenna=<TypeId name>"""
    cfg = {}
    for line in stdout.splitlines():
        if line.startswith("GNB_CONFIG "):
            kv = dict(item.split("=", 1) for item in line.split()[1:])
            cfg[int(kv["id"])] = kv
    return cfg


def test_distance_is_measured_to_the_sc_txt_position_of_the_selected_gnb(tmp_path):
    gnbs = read_gnbs(SC)
    with ThreadPoolExecutor(len(gnbs)) as pool:
        traces = dict(zip(gnbs, pool.map(lambda g: run_gnb(g, str(tmp_path))[0], gnbs)))
    wrong = {}
    for g, df in traces.items():
        assert len(df) > 0
        ue = np.array([[float(v) for v in s.split(":")] for s in df["UE Position"]])
        err = np.abs(np.linalg.norm(ue - gnbs[g], axis=1) - df["Distance"].to_numpy()).max()
        if err > 0.01:
            wrong[g] = round(float(err), 3)
    assert not wrong, f"gNBs not at their sc.txt position (max distance error in m): {wrong}"


def test_every_gnb_gets_the_sc_txt_band_position_power_and_antenna(tmp_path):
    sc = read_sc(SC)
    _, stdout = run_gnb(0, str(tmp_path))
    cfg = parse_gnb_config(stdout)
    assert sorted(cfg) == sorted(sc), f"GNB_CONFIG lines for {sorted(cfg)}, sc.txt has {sorted(sc)}"
    wrong = []
    for g, f in sc.items():
        c = cfg[g]
        pos = np.array([float(v) for v in c["pos"].split(":")])
        if np.abs(pos - np.array([float(v) for v in f[1:4]])).max() > 1e-6:
            wrong.append(f"gNB {g}: pos {c['pos']} != {f[1:4]}")
        if int(c["band"]) != int(f[4]):
            wrong.append(f"gNB {g}: band {c['band']} != {f[4]}")
        if abs(float(c["txPower"]) - float(f[5])) > 1e-6:
            wrong.append(f"gNB {g}: txPower {c['txPower']} != {f[5]}")
        if c["antenna"] != ANTENNA[f[6]]:
            wrong.append(f"gNB {g}: antenna {c['antenna']} != {ANTENNA[f[6]]}")
    assert not wrong, "\n".join(wrong)
