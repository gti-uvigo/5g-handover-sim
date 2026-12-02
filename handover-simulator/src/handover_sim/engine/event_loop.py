"""Per-UE event loop shared by the measurement based algorithms (A3, CHO): attachment, measurement
timer, handover penalty and per-interval metrics."""
import logging

import numpy as np

from handover_sim.engine.context import run_per_ue
from handover_sim.inputs import get_gnb_data

# tolerance for comparisons of accumulated float timers (0.1 s steps)
TIME_EPS = 1e-9


def rsrp_matrix(dataframes, column="Rsrp"):
    """RSRP of every gNB (rows) at every interval (columns) for one UE.

    All the traces of a UE must be sampled at the same instants: row k of every trace is
    interval k (get_gnb_data relies on it too).
    """
    times = dataframes[0]["Time"].to_numpy()
    for gnb_id, df in enumerate(dataframes):
        if len(df) != len(times) or not np.array_equal(df["Time"].to_numpy(), times):
            raise ValueError(f"trace of gNB {gnb_id} is not aligned in time with the trace of gNB 0")
    return np.vstack([df[column].to_numpy(dtype=float) for df in dataframes])


def strongest_neighbour(rsrp_column, connected_gnb_id):
    """Index of the gNB with the highest RSRP other than the serving one (first one on ties)."""
    best_id, best_value = None, float("-inf")
    for gnb_id, value in enumerate(rsrp_column):
        if gnb_id != connected_gnb_id and value > best_value:
            best_id, best_value = gnb_id, value
    return best_id


def interval_metrics(time, connected_gnb_id, connected_gnb, ue_row, handovers, accumulators):
    """Per-interval UE record of the event based simulators (A3, CHO).

    connected_gnb is the trace row of the serving gNB in this interval (None if not connected);
    ue_row is any trace row of the UE in this interval, used for its position and time when it is
    not connected. accumulators = (tx_packets, tx_bytes, rx_packets, rx_bytes) totals so far.
    """
    tx_packets_acc, tx_bytes_acc, rx_packets_acc, rx_bytes_acc = accumulators
    if connected_gnb is not None:
        row = connected_gnb
        values = dict(Throughput=row["Throughput"], TxPacketsDiff=row["TxPacketsDiff"],
                      TxBytesDiff=row["TxBytesDiff"], RxPacketsDiff=row["RxPacketsDiff"],
                      RxBytesDiff=row["RxBytesDiff"], Latency=row["LatencySum"], Jitter=row["JitterSum"],
                      LostPackets=row["LostPacketsDiff"], Distance=row["Distance"], Rsrp=row["Rsrp"])
    else:
        row = ue_row
        values = dict(Throughput=0, TxPacketsDiff=0, TxBytesDiff=0, RxPacketsDiff=0, RxBytesDiff=0,
                      Latency=0, Jitter=0, LostPackets=0, Distance=None, Rsrp=None)
    tx_packets_acc += values["TxPacketsDiff"]
    tx_bytes_acc += values["TxBytesDiff"]
    rx_packets_acc += values["RxPacketsDiff"]
    rx_bytes_acc += values["RxBytesDiff"]
    metrics = {
        "Time": time,
        "GNodeB": connected_gnb_id,
        "Throughput": values["Throughput"],
        "TxPacketsAcc": tx_packets_acc,
        "TxBytesAcc": tx_bytes_acc,
        "TxBytesDiff": values["TxBytesDiff"],
        "TxPacketsDiff": values["TxPacketsDiff"],
        "RxBytesAcc": rx_bytes_acc,
        "RxPacketsAcc": rx_packets_acc,
        "RxBytesDiff": values["RxBytesDiff"],
        "RxPacketsDiff": values["RxPacketsDiff"],
        "Latency": values["Latency"],
        "Jitter": values["Jitter"],
        "LostPackets": values["LostPackets"],
        "Distance": values["Distance"],
        "Rsrp": values["Rsrp"],
        "UE Position": row["UE Position"],
        "Handovers": handovers,
        "System Time": row["System Time"],
    }
    return metrics, (tx_packets_acc, tx_bytes_acc, rx_packets_acc, rx_bytes_acc)


def simulate_event_ue(user, dataframes, intervals, interval, NrMeasureInt, decision_parameter, penalty_time,
                      penalty_dict, decider):
    """Event loop of the measurement based algorithms (A3, CHO) for one UE; decider holds the decision.

    The UE attaches to the strongest gNB in interval 0, or in the first interval where some gNB has a finite
    RSRP (no penalty, no handover). Every NrMeasureInt, when
    no handover is in progress, decider.decide(index, rsrp, serving_id) returns the target gNB or None;
    decider.reset() is called after a handover. A decision taken in interval k takes effect in interval
    k+1, and the metrics of interval k are those of the serving gNB in row k of its trace.
    """
    logging.info(f"Simulating UE {user}")
    ue_results = []
    rsrp = rsrp_matrix(dataframes, decision_parameter)
    handovers = 0
    nr_timer = 0
    handover_started = False
    handover_remaining_time = 0
    connected_gnb_id = None
    accumulators = (0, 0, 0, 0)

    for index, match_interval in enumerate(intervals):
        if connected_gnb_id is None:
            # attachment (no penalty, no handover); retried until some gNB has a finite RSRP
            connected_gnb_id = strongest_neighbour(rsrp[:, index], None)
        connected_gnb = None
        if connected_gnb_id is not None:
            connected_gnb = get_gnb_data(connected_gnb_id, dataframes, index).copy()
            if handover_remaining_time > 0:
                connected_gnb = apply_penalty(connected_gnb, penalty_dict, handover_remaining_time, interval)
                handover_remaining_time -= interval
                if handover_remaining_time <= TIME_EPS:
                    handover_remaining_time = 0
        metrics, accumulators = interval_metrics(match_interval, connected_gnb_id, connected_gnb,
                                                 dataframes[0].iloc[index], handovers, accumulators)
        ue_results.append(metrics)

        nr_timer += interval
        if nr_timer < NrMeasureInt - TIME_EPS:
            continue
        nr_timer -= NrMeasureInt
        # a new handover can be evaluated once the penalty of the previous one is over
        if handover_started and handover_remaining_time == 0:
            handover_started = False
        if handover_started or connected_gnb_id is None:
            continue
        target = decider.decide(index, rsrp, connected_gnb_id)
        if target is None:
            continue
        connected_gnb_id = target
        handover_started = True
        handover_remaining_time = penalty_time
        handovers += 1
        decider.reset()
    return ue_results


def _event_task(user, ctx, make_decider):
    return simulate_event_ue(user, ctx.simDataframes[user], ctx.intervals, ctx.interval, ctx.NrMeasureInt,
                             ctx.decision_parameter, ctx.penalty_time, ctx.penalty_dict, make_decider(ctx, user))


def event_simulation(make_decider):
    """simulate(ctx) of a measurement based algorithm: make_decider(ctx, user) builds the decider of a UE.
    make_decider must be a module level function (it is sent to the pool processes)."""
    def simulate(ctx):
        return run_per_ue(_event_task, ctx, make_decider)
    return simulate
def apply_penalty(connected_gnb, penalty_dict, time, interval):

    if connected_gnb is not None and penalty_dict is not None:
            for key in penalty_dict:
                # raw ns-3 trace rows name the latency column LatencySum; the DDQN environment renames it to Latency
                if key == "Latency" and "Latency" not in connected_gnb and "LatencySum" in connected_gnb:
                    key_in_row = "LatencySum"
                else:
                    key_in_row = key
                if key_in_row in connected_gnb:
                    if time > interval:
                        penalty_value = penalty_dict[key]
                    else:
                        penalty_value = penalty_dict[key] * (time / interval)
                        
                    connected_gnb.loc[key_in_row] += penalty_value

    return connected_gnb
