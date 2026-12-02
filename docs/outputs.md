# Outputs

## Where the files go

| Run | Traces | Results |
|-----|--------|---------|
| `python -m handover_sim` (runs ns-3) | `handover-simulator/traces/<YYYY-MM-DD_HH-MM-SS>/` | `results/` inside that trace folder |
| `--trace DIR` | `DIR` (read only) | `DIR/results/` |
| `--trace DIR --output OUT` | `DIR` (read only) | `OUT/results/`, plus a copy of `parameters.json` in `OUT` |

```
<trace folder>/
├── parameters.json                 # parameters of the ns-3 run, see configuration.md
├── <ue>/<gnb>/traces.csv           # one ns-3 run per UE-gNB pair
└── results/<algorithm>/            # 3GPP_A3, 3GPP_REL16_CHO, SBGH, ideal-SBGH, DDQN
    ├── ue-ideal/UE-<i>.csv
    ├── gnb/GNB-<j>.csv
    ├── ue-restricted/UE-<i>.csv
    ├── scenario.csv
    ├── scenario-score.txt
    └── train_results/              # DDQN only, when trained in this run: agent_<i>_{policy,target}.npz, rewards.csv
```

Every CSV has one row per interval (`--int`, 0.1 s by default).

## ns-3 traces: `<ue>/<gnb>/traces.csv`

Written by `network-simulator/traces.cc` for one UE and one gNB (the UE is attached to that gNB for the whole
run). FlowMonitor counters are cumulative since t = 0.

| Column | Meaning |
|--------|---------|
| `Time` | simulation time (s) |
| `TxBytes`, `TxPackets` | sent by the remote host (cumulative) |
| `RxBytes`, `RxPackets` | received by the UE (cumulative; bytes include headers) |
| `LatencySum`, `JitterSum` | mean delay and jitter per received packet since t = 0 (s) |
| `LatencyLast` | delay of the last received packet (s) |
| `LostPackets` | lost packets (cumulative) |
| `Distance` | UE-gNB distance (m) |
| `Rsrp` | RSRP measured by the UE (dBm); `-inf` while no packet has been received |
| `UE Position` | `x:y:z` (m) |
| `System Time` | wall clock time of the line |

When the traces are loaded (`inputs.load_dataframes`), `LatencySum` and `JitterSum` become the mean of each
interval, and the CLI adds `TxBytesDiff`, `TxPacketsDiff`, `RxBytesDiff`, `RxPacketsDiff`, `LostPacketsDiff`
(per interval; the first row keeps its value) and `Throughput` = `RxBytesDiff` * 8 / interval (bit/s).

## Results of an algorithm

The algorithm only chooses the serving gNB of every UE in every interval; `engine/results.py` writes the
same files for all of them.

**`ue-ideal/UE-<i>.csv`**: what the UE gets from its serving gNB if the gNB had no capacity limit, i.e. the
trace row of that gNB. `GNodeB` is the serving gNB (empty when the UE is not connected; -1 for a DDQN UE
not admitted anywhere), `Handovers` the handovers so far, `Latency` includes the handover penalty.

```
Time,GNodeB,Throughput,TxPacketsAcc,TxBytesAcc,TxBytesDiff,TxPacketsDiff,RxBytesAcc,RxPacketsAcc,RxBytesDiff,
RxPacketsDiff,Latency,Jitter,LostPackets,Distance,Rsrp,UE Position,Handovers,System Time
```

**`gnb/GNB-<j>.csv`**: the UEs served by gNB j added up, plus the occupation model. The capacity is
`GnbCapacity` = 4 bit/s/Hz x `GNB_Bandwidth_Hz` of its band ([scenario file](scenario-format.md)),
`Occupation` = offered throughput / capacity. With an occupation of 1 or more the throughput is scaled by
1 / occupation and the excess packets are lost (`simLostPackets`); `SimLatency` is the M/D/1 waiting time
of a packet of `packetSize` bytes, added to the channel latency.

```
Time,Throughput,TxBytesDiff,TxPacketsDiff,RxBytesDiff,RxPacketsDiff,Latency,Jitter,LostPackets,simLostPackets,
ConnectedUEs,MeanThroughput,Occupation,offeredRate,GnbCapacity,ChannelDelay,ChannelPacketLoss,PLostPackets,
SimLatency,RxPacketsAcc,RxBytesAcc,TxPacketsAcc,TxBytesAcc,Handovers
```

**`ue-restricted/UE-<i>.csv`**: the `ue-ideal` row with the occupation model of its serving gNB applied
(throughput, latency, received and lost packets), plus `SimLatency` and `PLostPackets` (lost / (received +
lost)). These are the per-UE results to compare algorithms.

**`scenario.csv`**: one row per interval over all gNBs: sums of the traffic columns and `ConnectedUEs`,
`Latency` and `Jitter` weighted by throughput, `Occupation` and `PLostPackets` averaged over the gNBs,
`MeanThroughput` = throughput / number of gNBs.

**`scenario-score.txt`**: received data of the whole run, in MB (last `RxBytesAcc` of `scenario.csv` / 10^6).
