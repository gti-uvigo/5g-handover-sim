# Configuration

The CLI is `python -m handover_sim`, run from `handover-simulator/src` (the default `--sc` and `--wp` paths are
relative to that folder). `python -m handover_sim --help` lists every option.

```bash
cd handover-simulator/src
python3 -m handover_sim                                   # new ns-3 run, then every algorithm
python3 -m handover_sim --trace ../traces/<run-folder>    # reuse ns-3 traces
python3 -m handover_sim --config my_experiment.yaml
```

## Options

### ns-3 run

Used only when the CLI runs ns-3 (no `--trace`); they are recorded in `parameters.json`.

| Option | Default | Meaning |
|--------|---------|---------|
| `--nUEs` | `5` | Number of UEs (one ns-3 process per UE and gNB) |
| `--simTime` | `10` | Simulated time (s) |
| `--int` | `0.1` | Interval between two trace lines (s); also the time step of the handover simulation |
| `--seed` | `1234` | ns-3 seed of UE i is `seed + i`; it also drives the waypoint choices of that UE. In the handover simulation it seeds the DDQN agents (A3, CHO and SBGH are deterministic) |
| `--sc` | `../../handover-simulator/scenario/sc.txt` | [Scenario file](scenario-format.md) |
| `--wp` | `../../handover-simulator/waypoints/wp.txt` | [Waypoints file](scenario-format.md#waypoints-file-wptxt); `--wp ""` gives a random walk |
| `--tolerance` | `1` | Distance (m) at which a waypoint counts as reached |
| `--speed` | `10` | Random walk only: UE speed (m/s). With waypoints the speed comes from `SPEED_INTERVAL` |
| `--trayectoryTime` | `5` | Random walk only: time between two direction changes (s) |
| `--packetSize` | `1000` | UDP payload (bytes) |
| `--bitRate` | `380e6` | Downlink UDP rate offered to the UE (bit/s) |
| `--MaxPackets` | `0` | Packets sent per flow, 0 = unlimited |
| `--errorModel` | `ns3::NrEesmCcT1` | 5G-LENA error model: `ns3::NrEesmCcT1`, `ns3::NrEesmCcT2`, `ns3::NrEesmIrT1`, `ns3::NrEesmIrT2`, `ns3::NrLteMiErrorModel` |
| `--logging` | `0` | 1: enables the ns-3 `UdpClient`/`UdpServer` log components (they print only in a debug build of ns-3) and prints the ns-3 paths |
| `--gnb` | `0` | Accepted but not used (each ns-3 process gets its gNB from the CLI) |

### Handover simulation

| Option | Default | Meaning |
|--------|---------|---------|
| `--trace` | | Existing trace folder: skips ns-3 and reads its `parameters.json` |
| `--output` | trace folder | With `--trace`: write `results/<algorithm>/` here and copy `parameters.json` |
| `--algorithms` | all | Comma separated subset of `3GPP_A3,3GPP_REL16_CHO,SBGH,ideal-SBGH,DDQN`; they always run in this order |
| `--workers` | CPU count | Processes of the per-UE pool of A3 and CHO (each holds a copy of the traces) |
| `--Hys` | `5` | A3 hysteresis (dB) |
| `--A3Offset` | `3` | A3 offset (dB) |
| `--ttt` | `0.1` | Time to trigger (s) |
| `--NrMeasureInt` | `0.1` | Time between two measurements of A3 and CHO (s) |
| `--HOInterval` | `0.1` | Duration of the handover penalty (s); A3 and CHO do not start another handover until it ends |
| `--alpha` | `5000` | SBGH score weight (see [algorithms](algorithms.md#3-score-based-greedy-handover-sbgh)) |
| `--beta` | `1000` | Passed to the SBGH score, which does not use it |
| `--run` | `$RUN` or `1` | Repetition index of the DDQN random streams: runs with the same `--seed` and another `--run` are independent repetitions |
| `--ddqn-weights` | | Folder with trained agents `agent_<i>_{policy,target}.npz`; UE i uses agent i mod n. Without it the agents are first trained on the trace |
| `--ddqn-train-only` | | Only train the DDQN agents on the trace and save them in this folder |
| `--ddqn-episodes` | `900` | Offline DDQN training episodes |
| `--ddqn-online-replay-every` | `100` | Intervals between two replays of the online learning during the DDQN evaluation; 0 freezes the trained agents |
| `--config` | | YAML file, see below |

With `--trace`, `Hys`, `A3Offset`, `NrMeasureInt` and the time to trigger come from `parameters.json` unless
they are given on the command line or in the YAML file; the number of UEs, the interval and the packet size
always come from `parameters.json`. The scenario is not stored with the traces: pass the same `--sc` that
produced them.

## YAML file

The keys are the option names as Python attributes (`int`, `HOInterval`, `ddqn_weights`,
`ddqn_online_replay_every`, ...). A YAML value replaces the command line one, and keys that are not options
are ignored. The values are checked like command line ones (unknown algorithms, negative replay period).

```yaml
trace: ../traces/2026-11-30_17-41-09
algorithms: 3GPP_A3,3GPP_REL16_CHO
Hys: 3.0
A3Offset: 2.0
ttt: 0.08
workers: 8
```

## Handover penalty

`PENALTY_DICT = {"Latency": 0.020}` in `handover_sim/cli.py`: after every handover the latency of the new
serving gNB gets 20 ms more during `--HOInterval` (in proportion for a fraction of an interval). It applies
to every algorithm. The first attachment of a UE is not a handover and has no penalty.

## parameters.json

Written in the trace folder after a ns-3 run (this one is the 20-UE trace of the paper reproduction):

```json
{
    "debug": false,
    "simTime": 1000.0,
    "max_packets": 0,
    "seed": 1234,
    "nUEs": 20,
    "interval": 0.1,
    "errorModel": "ns3::NrEesmCcT1",
    "tolerance": 1,
    "Hys": 5,
    "NrMeasureInt": 0.1,
    "A3Offset": 3,
    "packetSize": 1000,
    "bitRate": 380000000.0,
    "timeToTrigger": 0.1,
    "speed": 10.0,
    "trayectoryTime": 5.0
}
```

With `--trace ... --output OUT` a copy with the handover parameters actually used goes to `OUT`.
