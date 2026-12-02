"""Inputs of the simulator: the scenario file (sc.txt) and the ns-3 traces of every UE towards every gNB."""
import os

import pandas as pd

PARAMETERS_FILE_NAME = "parameters.json"


def get_gnb_data(gnb_id,dataframes, index):
    """Get the data of a gNB for a given interval.

    Args:
        gnb_id (int): The ID of the gNB.
        dataframes (list): A list of lists of dataframes containing the simulation data.
        index (float): index of the interval to be analyzed.

    Returns:
        DataFrame: The data of the gNB for the given interval.
    """
    return  dataframes[gnb_id].iloc[index]


def parse_scenario_file(filename):
    """Parse the scenario file and return the scenario information.

    Args:
        filename (str): The name of the scenario file.

    Returns:
        dict (scenario_info): A dictionary containing the scenario information.
        
        
        The scenario_info dictionary has the following structure:
            
            {
                'scenario_dimensions': {
                    'min_x': float,
                    'min_y': float,
                    'max_x': float,
                    'max_y': float
                },
                'bands': [
                    {
                        'Band_ID': int,
                        'Central_Frequency_Hz': float,
                        'User_Bandwidth_Hz': float,
                        'GNB_Bandwidth_Hz': float
                    },
                    ...
                ],
                'gnbs': [
                    {
                        'GNB_ID': int,
                        'Position_X': float,
                        'Position_Y': float,
                        'Position_Z': float,
                        'Band_ID': int,
                        'Transmission_Power_dBm': float,
                        'Type': str
                    },
                    ...
                ]
            }
    """
    
    
    scenario_info = {
        'scenario_dimensions': {},
        'bands': [],
        'gnbs': []
    }

    with open(filename, 'r') as file:
        for line in file:
            line = line.strip()
            if not line or line.startswith('#'):
                # Skip empty lines and comments
                continue
            elif line.startswith('!'):
                # Parse scenario dimensions
                dimensions = line[1:].split(" ")  # Skip the first element, it's a comment
                scenario_info['scenario_dimensions']['min_x'] = float(dimensions[0])
                scenario_info['scenario_dimensions']['max_x'] = float(dimensions[1])
                scenario_info['scenario_dimensions']['min_y'] = float(dimensions[2])
                scenario_info['scenario_dimensions']['max_y'] = float(dimensions[3])
            elif line.startswith('*'):
                # Parse band data
                band_info = line[1:].split()
                band_id, central_frequency, user_bw, gnb_bw = map(float, band_info)
                scenario_info['bands'].append({
                    'Band_ID': int(band_id),
                    'Central_Frequency_Hz': central_frequency,
                    'User_Bandwidth_Hz': user_bw,
                    'GNB_Bandwidth_Hz': gnb_bw
                })
            else:
                # Parse gNodeB data
                gnb_info = line.split()
                gnb_id, position_x, position_y, position_z, band_id, transmission_power, gnb_type = gnb_info
                scenario_info['gnbs'].append({
                    'GNB_ID': int(gnb_id),
                    'Position_X': position_x,
                    'Position_Y': position_y,
                    'Position_Z': position_z,
                    'Band_ID': int(band_id),
                    'Transmission_Power_dBm': transmission_power,
                    'Type': gnb_type
                })

    return scenario_info


def per_interval_mean(df, column):
    """Per-interval mean of a column that ns-3 writes as a running mean since t=0.

    sim.cc stores LatencySum = delaySum / rxPackets and JitterSum = jitterSum / rxPackets with
    FlowMonitor's cumulative counters. With Rx = RxPackets (cumulative):
    X_int[i] = (X[i] * Rx[i] - X[i-1] * Rx[i-1]) / (Rx[i] - Rx[i-1]); the first row keeps X[0],
    and an interval without received packets gets 0.
    """
    rx = df["RxPackets"].astype(float)
    total = df[column].astype(float) * rx
    d_rx = rx.diff()
    d_total = total.diff()
    d_rx.iloc[0] = rx.iloc[0]
    d_total.iloc[0] = total.iloc[0]
    out = (d_total / d_rx.where(d_rx > 0)).fillna(0.0)
    return out


def load_dataframes(traces_sim_folder, nUEs, nGnb):
    """
    Load the dataframes from the traces_sim_folder.
    Args:
    
        traces_sim_folder (str): The folder where the traces are stored.
        nUEs (int): The number of UEs.
        nGnb (int): The number of gNBs.

    Raises:
        FileNotFoundError: If the file is not found.

    Returns:
        list: A list of lists of dataframes (LatencySum and JitterSum converted by per_interval_mean).
    """
    dataframes = []
    for iUE in range(nUEs):
        node_dataframes = []
        for iGnb in range(nGnb):
            file_name = os.path.join(traces_sim_folder, str(iUE), str(iGnb), "traces.csv")
            if os.path.isfile(file_name):
                df = pd.read_csv(file_name)
                # LatencySum and JitterSum come cumulative from ns-3; every consumer wants the interval value
                for column in ("LatencySum", "JitterSum"):
                    if column in df.columns and "RxPackets" in df.columns:
                        df[column] = per_interval_mean(df, column)
                node_dataframes.append(df)
            else:
                raise FileNotFoundError(f"File {file_name} not found.")
        dataframes.append(node_dataframes)
    return dataframes
            




def frequency_range(frequency_hz):
    """3GPP frequency range of a carrier: FR1 (410 MHz - 7.125 GHz), FR2 (24.25 - 52.6 GHz) or Unknown."""
    frequency_ghz = frequency_hz / 1e9
    if 0.41 <= frequency_ghz <= 7.125:
        return "FR1"
    if 24.25 <= frequency_ghz <= 52.6:
        return "FR2"
    return "Unknown"


def gnb_frequency_ranges(scenario):
    """FR1 / FR2 / Unknown of every gNB of the scenario, from the band it uses."""
    return [frequency_range(scenario["bands"][gnb["Band_ID"]]["Central_Frequency_Hz"]) for gnb in scenario["gnbs"]]


def add_diff_columns(dataframes, interval):
    """Per-interval *Diff columns and Throughput (bps) of every trace, in place.

    ns-3 writes the packet and byte counters cumulative; the first interval keeps the value itself.
    """
    for ue_dataframes in dataframes:
        for df in ue_dataframes:
            for column in ("TxPackets", "TxBytes", "RxPackets", "RxBytes", "LostPackets"):
                df[column + "Diff"] = df[column].diff()
                df.loc[0, column + "Diff"] = df.loc[0, column]
            df["Throughput"] = (df["RxBytesDiff"] * 8) / interval
