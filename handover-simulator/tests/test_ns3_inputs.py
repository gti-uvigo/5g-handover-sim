"""Malformed sc.txt / wp.txt must stop the ns-3 program with a message, not crash it or run with garbage.

Runs the real ns-3 binary (only present in the Docker image), as test_ns3_geometry.py does.
"""
import glob
import os
import subprocess

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
SIM_ROOT = os.path.dirname(HERE)
SC = os.path.join(SIM_ROOT, "scenario", "sc.txt")
WP = os.path.join(SIM_ROOT, "waypoints", "wp.txt")
NS3_GLOB = os.environ.get("NS3_SIM", "/app/ns-3-dev/build/scratch/network-simulator/ns3*-sim-optimized")
BINARIES = glob.glob(NS3_GLOB)

pytestmark = pytest.mark.skipif(not BINARIES, reason=f"ns-3 binary not found ({NS3_GLOB})")


def run(tmp_path, sc=SC, wp=WP):
    out = tmp_path / "out"
    out.mkdir()
    cmd = [BINARIES[0], f"--path={out}/", "--simTime=0.3", "--gnb=0", f"--sc={sc}", f"--wp={wp}"]
    return subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=300)


def test_waypoints_with_a_single_spawn_point_are_rejected(tmp_path):
    text = open(WP).read().replace("SPAWN_POINTS\n0\n2\n5\n6\n", "SPAWN_POINTS\n0\n")
    assert "SPAWN_POINTS\n0\n\n" in text
    wp = tmp_path / "wp.txt"
    wp.write_text(text)
    result = run(tmp_path, wp=wp)
    assert result.returncode == 1, result.stdout[-500:]
    assert "spawn points" in result.stdout


def test_malformed_band_line_is_rejected(tmp_path):
    text = open(SC).read()
    assert "*0 3.5e9 20e6" in text
    sc = tmp_path / "sc.txt"
    sc.write_text(text.replace("*0 3.5e9 20e6", "*0 3.5GHz 20e6"))
    result = run(tmp_path, sc=sc)
    assert result.returncode == 1, result.stdout[-500:]
    assert "Error parsing band line" in result.stdout
