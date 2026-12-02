"""Blank lines of the waypoints file must not change the ns-3 run.

The reader of sim.cc before the refactor turned each blank line into one more entry of its section, with the
values of the previous line (an extra spawn point in wp.txt). Runs the real ns-3 binary (only present in the
Docker image) with wp.txt as is and without its blank lines.
"""
import glob
import os
import subprocess

import pandas as pd
import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
SIM_ROOT = os.path.dirname(HERE)
SC = os.path.join(SIM_ROOT, "scenario", "sc.txt")
WP = os.path.join(SIM_ROOT, "waypoints", "wp.txt")
NS3_GLOB = os.environ.get("NS3_SIM", "/app/ns-3-dev/build/scratch/network-simulator/ns3*-sim-optimized")
BINARIES = glob.glob(NS3_GLOB)

pytestmark = pytest.mark.skipif(not BINARIES, reason=f"ns-3 binary not found ({NS3_GLOB})")


def run(wp, out, seed):
    path = str(out) + "/"
    os.makedirs(path)
    cmd = [BINARIES[0], f"--path={path}", "--simTime=0.5", "--gnb=0", f"--sc={SC}", f"--seed={seed}",
           "--int=100000", f"--wp={wp}"]
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return pd.read_csv(path + "traces.csv").drop(columns=["System Time"])


@pytest.mark.parametrize("seed", [1234, 1235, 1240])
def test_blank_lines_of_the_waypoints_file_are_ignored(tmp_path, seed):
    with open(WP) as f:
        lines = f.read().splitlines()
    assert "" in lines, "wp.txt has no blank line left to test"
    compact = tmp_path / "wp-compact.txt"
    compact.write_text("\n".join(line for line in lines if line.strip()) + "\n")
    pd.testing.assert_frame_equal(run(WP, tmp_path / "as-is", seed), run(compact, tmp_path / "compact", seed))
