"""Post-processing shared by every algorithm: from the ue-ideal traces to the gNB, ue-restricted and
scenario results (occupation model applied)."""
import logging
import os

import pandas as pd

from handover_sim.network.capacity import get_datarate
from handover_sim.network.occupation import apply_channel_simulation, calculate_lost_packets, calculate_occupation
from handover_sim.network.scoring import calculate_algorithm_score


def simulate_gnb(gnb, intervals, nUEs, ueResults_df, scenario=None, packetSize=int):
    gnbResults = []
    gnb_band = scenario['gnbs'][gnb]['Band_ID']
    gnb_bw = scenario["bands"][gnb_band]["GNB_Bandwidth_Hz"]
    gnb_capacity = get_datarate(gnb_bw)
    for index, interval in enumerate(intervals):
        interval_data = []
        for ue in range(nUEs):

            ue_data = ueResults_df[ue].iloc[index] if ueResults_df[ue].iloc[index]["GNodeB"] == gnb else None
            if ue_data is not None:
                interval_data.append(ue_data)

        if interval_data:
            connectedUEs = len(interval_data)
            throughput_sum = 0
            latency_sum = 0
            rx_packets_diff_sum = 0
            
            channel_packet_loss = 0

            for data in interval_data:
                throughput_sum += data["Throughput"]
                latency_sum += data["Latency"]*data["Throughput"]
                rx_packets_diff_sum += data["RxPacketsDiff"]
                
            
                channel_packet_loss += data["LostPackets"]
            # connected UEs may carry no traffic: 0, not 0/0
            latency_sum = latency_sum / throughput_sum if throughput_sum > 0 else 0
            occupation = calculate_occupation(gnb_capacity, throughput_sum)


            # latency_sum is already the throughput weighted mean over the UEs
            channel_delay = latency_sum
            sim_packet_loss = min(calculate_lost_packets(occupation, rx_packets_diff_sum), rx_packets_diff_sum)
            interval_data_aggregated = {
                "Time": interval,
                "Throughput": throughput_sum,
                "TxBytesDiff": sum(data["TxBytesDiff"] for data in interval_data),
                "TxPacketsDiff": sum(data["TxPacketsDiff"] for data in interval_data),
                "RxBytesDiff": sum(data["RxBytesDiff"] for data in interval_data),
                "RxPacketsDiff": rx_packets_diff_sum,
                "Latency": latency_sum,
                "Jitter": sum(data["Jitter"] for data in interval_data),
                # only the channel loss: apply_channel_simulation adds the simulated one
                "LostPackets": channel_packet_loss,
                "simLostPackets": sim_packet_loss,
                "ConnectedUEs": connectedUEs,
                "MeanThroughput": throughput_sum / connectedUEs,
                "Occupation": occupation,
                "offeredRate": throughput_sum,
                "GnbCapacity": gnb_capacity,
                "ChannelDelay": channel_delay,
                "ChannelPacketLoss": channel_packet_loss,
                "PLostPackets": calculate_lost_packets(occupation, rx_packets_diff_sum, 0)/rx_packets_diff_sum if rx_packets_diff_sum != 0 else 0,
            }
            interval_data_aggregated = apply_channel_simulation(interval_data_aggregated, occupation, gnb_capacity, packet_length=packetSize)
            gnbResults.append(interval_data_aggregated)
        else:
            gnbResults.append({
                "Time": interval,
                "Throughput": 0,
                "TxPacketsAcc": 0,
                "TxBytesAcc": 0,
                "TxBytesDiff": 0,
                "TxPacketsDiff": 0,
                "RxBytesAcc": 0,
                "RxPacketsAcc": 0,
                "RxBytesDiff": 0,
                "RxPacketsDiff": 0,
                "Latency": 0,
                "Jitter": 0,
                "LostPackets": 0,
                "simLostPackets": 0,
                "ConnectedUEs": 0,
                "MeanThroughput": 0,
                "Occupation": 0,
                "SimLatency": 0,
                "PLostPackets": 0,
                "Handovers": 0,
            })
        
    # running sums of the (already loss-reduced) diffs, including the current interval
    acc = {"RxPacketsDiff": 0, "RxBytesDiff": 0, "TxPacketsDiff": 0, "TxBytesDiff": 0}
    for i in range(0, len(gnbResults)):
        for key in acc:
            acc[key] = acc[key] + gnbResults[i][key]
        gnbResults[i]["RxPacketsAcc"] = acc["RxPacketsDiff"]
        gnbResults[i]["RxBytesAcc"] = acc["RxBytesDiff"]
        gnbResults[i]["TxPacketsAcc"] = acc["TxPacketsDiff"]
        gnbResults[i]["TxBytesAcc"] = acc["TxBytesDiff"]

    return gnbResults


# Takes the results of the gNB and recalculates the metric for the UEs with the occupation model
def simulate_user_restricted(ueResults_df, gnbResults_list, ue, intervals, packetSize):
    # Initialize an empty DataFrame to store results
    results = []

    # Take the data from the UE
    ue_data = ueResults_df[ue]

    # Iterate over the intervals
    for i in range(len(intervals)):
        # Take the UE data for the interval (should be one and only one row)
        ue_interval_data = ue_data.iloc[i]

        # Take the gNB connected to the UE
        gnb =ue_interval_data["GNodeB"]

        # not connected: NaN in the event based traces, -1 for a DDQN UE not admitted anywhere
        if pd.isna(gnb) or gnb < 0:
            ue_interval_data = ue_interval_data.copy()
            ue_interval_data["Latency"] = 0
            ue_interval_data['PLostPackets'] = 0
            ue_interval_data['SimLatency'] = 0

            results.append(ue_interval_data)
            continue

        # Take the gNB data for the interval
        gnb_data =gnbResults_list[int(gnb)]
        gnb_interval_data = gnb_data.iloc[i]

        # Get the occupation
        occupation = gnb_interval_data["Occupation"]

        # Channel simulation for the UE
        ue_interval_data = apply_channel_simulation(ue_interval_data, occupation, gnb_interval_data["GnbCapacity"], packetSize)
        
        # Append the modified UE interval data to the results DataFrame
        results.append(ue_interval_data)
    results = pd.DataFrame(results)
    return results


def aggregate_scenario(gnb_results, nGnbs):
    """Per-Time scenario table from the results of every gNB (what scenario.csv holds).

    Sums for traffic, Latency and Jitter weighted by Throughput (0 when nothing is carried),
    Occupation and PLostPackets averaged over the gNBs, MeanThroughput = Throughput / nGnbs.
    """
    df = pd.concat(gnb_results)
    df = df.assign(_latency=df["Latency"] * df["Throughput"], _jitter=df["Jitter"] * df["Throughput"])
    sums = ["Throughput", "TxPacketsAcc", "TxBytesAcc", "TxBytesDiff", "TxPacketsDiff", "RxPacketsAcc",
            "RxBytesAcc", "RxBytesDiff", "RxPacketsDiff", "LostPackets", "ConnectedUEs", "_latency", "_jitter"]
    agg = {column: "sum" for column in sums}
    agg.update({"Occupation": "mean", "PLostPackets": "mean"})
    scenario = df.groupby("Time").agg(agg)
    throughput = scenario["Throughput"]
    scenario["Latency"] = (scenario.pop("_latency") / throughput).where(throughput > 0, 0.0)
    scenario["Jitter"] = (scenario.pop("_jitter") / throughput).where(throughput > 0, 0.0)
    scenario["MeanThroughput"] = throughput / nGnbs
    return scenario


def write_results(ctx, algorithm, ue_traces):
    """Post-processing shared by every algorithm: from the per-UE traces (what each UE would get with
    no gNB limit) to results/<algorithm>/{ue-ideal,gnb,ue-restricted,scenario.csv,scenario-score.txt}."""
    folder = os.path.join(ctx.output_folder, "results", algorithm)
    for sub in ("ue-ideal", "gnb", "ue-restricted"):
        os.makedirs(os.path.join(folder, sub), exist_ok=True)

    ue_ideal = [pd.DataFrame(trace) for trace in ue_traces]
    for ue, trace in enumerate(ue_ideal):
        trace.to_csv(os.path.join(folder, "ue-ideal", f"UE-{ue}.csv"), index=False)

    logging.info("Calculating gNB metrics")
    gnb_results = []
    for gnb in range(ctx.nGnbs):
        gnb_results.append(pd.DataFrame(
            simulate_gnb(gnb, ctx.intervals, ctx.nUEs, ue_ideal, ctx.scenario, ctx.packetSize)))
        gnb_results[gnb].to_csv(os.path.join(folder, "gnb", f"GNB-{gnb}.csv"), index=False)
        logging.info(f"GNB {gnb} finished")

    # the occupation of the gNBs gives the restricted throughput of the UEs
    logging.info("Calculating the restricted UE throughput")
    for ue in range(ctx.nUEs):
        restricted = pd.DataFrame(simulate_user_restricted(ue_ideal, gnb_results, ue, ctx.intervals, ctx.packetSize))
        restricted.to_csv(os.path.join(folder, "ue-restricted", f"UE-{ue}.csv"), index=False)
        logging.info(f"UE {ue} finished")

    logging.info("Calculating the scenario metrics")
    scenario_results = aggregate_scenario(gnb_results, ctx.nGnbs)
    scenario_results.to_csv(os.path.join(folder, "scenario.csv"))
    score = calculate_algorithm_score(scenario_results)
    logging.info(f"Scenario Score: {score}")
    with open(os.path.join(folder, "scenario-score.txt"), "w") as file:
        file.write(str(int(score)))
    return score


