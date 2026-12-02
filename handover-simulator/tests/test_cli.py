import os

import numpy as np
import pandas as pd
import pytest

from handover_sim import cli, inputs, ns3


def test_frequency_range_classifies_fr1_fr2_and_unknown():
    assert inputs.frequency_range(3.5e9) == "FR1"
    assert inputs.frequency_range(28e9) == "FR2"
    assert inputs.frequency_range(60e9) == "Unknown"


def test_gnb_frequency_ranges_follow_the_band_of_each_gnb():
    scenario = {"bands": [{"Central_Frequency_Hz": 3.5e9}, {"Central_Frequency_Hz": 28e9}],
                "gnbs": [{"Band_ID": 1}, {"Band_ID": 0}, {"Band_ID": 1}]}
    assert inputs.gnb_frequency_ranges(scenario) == ["FR2", "FR1", "FR2"]


def test_add_diff_columns_first_row_keeps_the_value_and_throughput_uses_the_interval():
    df = pd.DataFrame({"TxPackets": [2, 5], "TxBytes": [20, 50], "RxPackets": [1, 4],
                       "RxBytes": [10, 40], "LostPackets": [0, 1]})
    inputs.add_diff_columns([[df]], 0.5)
    assert list(df["RxBytesDiff"]) == [10, 30]
    assert list(df["TxPacketsDiff"]) == [2, 3]
    assert list(df["LostPacketsDiff"]) == [0, 1]
    assert np.allclose(df["Throughput"], [10 * 8 / 0.5, 30 * 8 / 0.5])


def test_parse_args_records_only_the_options_typed():
    args, explicit = cli.parse_args(["--Hys", "5", "--algorithms", "3GPP_A3"])
    assert args.Hys == 5 and args.A3Offset == 3
    assert "Hys" in explicit and "A3Offset" not in explicit


def test_parse_args_rejects_unknown_algorithms():
    with pytest.raises(SystemExit):
        cli.parse_args(["--algorithms", "nope"])


def test_parse_args_yaml_values_count_as_explicit(tmp_path):
    config = tmp_path / "c.yaml"
    config.write_text("A3Offset: 4\n")
    args, explicit = cli.parse_args(["--config", str(config)])
    assert args.A3Offset == 4 and "A3Offset" in explicit


def test_ns3_paths_from_the_src_folder(tmp_path):
    src = tmp_path / "repo" / "handover-simulator" / "src"
    paths = ns3.Ns3Paths.locate(str(src))
    assert paths.traces_dir == os.path.join(str(tmp_path / "repo" / "handover-simulator"), "traces")
    assert paths.ns3_dir == os.path.join(str(tmp_path / "repo"), "ns-3-dev") + os.sep
    assert paths.executable == os.path.join(paths.ns3_dir, "ns3")
    assert paths.simulation_exec.endswith("ns3.48-sim-optimized")
