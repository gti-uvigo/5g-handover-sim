# Architecture

Two layers connected by CSV files:

1. **Network simulator** (`network-simulator/`, C++, ns-3 3.48 + 5G-LENA 5.1): one run per UE and gNB writes
   what that UE would get from that gNB (throughput, latency, losses, RSRP) along its route.
2. **Handover simulator** (`handover-simulator/src/handover_sim/`, Python): reads all the traces and replays
   them through each handover algorithm. A handover is only a change of the trace that serves the UE, so
   ns-3 runs once and every algorithm reuses its traces.

## Data flow

1. `python -m handover_sim` parses the arguments and `sc.txt`.
2. Without `--trace`: it builds `scratch/network-simulator/sim.cc` (`./ns3 build`), creates
   `handover-simulator/traces/<YYYY-MM-DD_HH-MM-SS>/` and runs one ns-3 process per UE-gNB pair in a thread
   pool with one thread per CPU. Each writes `<ue>/<gnb>/traces.csv`; then the CLI writes `parameters.json`.
   A failed build or run stops the CLI.
3. It loads every trace into `simDataframes[ue][gnb]` and adds the per-interval columns
   ([outputs](outputs.md)).
4. It runs the selected algorithms of the registry (`algorithms/__init__.py`) in a fixed order. A3 and CHO
   simulate the UEs in a process pool (`--workers`); SBGH and DDQN couple the UEs and run in one process.
5. For every algorithm `engine/results.py` writes `results/<algorithm>/` ([outputs](outputs.md)).

## Network simulator

| File | Contents |
|------|----------|
| `sim.cc` | `main`: command line, seeds, input files |
| `simulation.{h,cc}` | `Simulate`: nodes, NR helpers, channel, bands, devices, core network, UDP flow, flow monitor |
| `scenario.{h,cc}` | `ReadScenario` (sc.txt) and the propagation scenario names |
| `waypoints.{h,cc}` | `ReadWaypoints` (wp.txt) and `WaypointWalker`, the waypoint mobility of the UE |
| `traces.{h,cc}` | `MeasureFlowStats` (one traces.csv line per interval) and the progress lines |

One run (`Simulate`) has every gNB of the scenario, each on the channel of its band, and a single UE attached
to the selected gNB for the whole run. A remote host behind the PGW (100 Gb/s, 10 ms link) sends a downlink
UDP flow at `--bitRate`. The channel is the 3GPP model of the `--scenario` option of `sim.cc` (default
`InH_OfficeOpen_LoS`; the Python CLI does not change it) without shadowing, with ideal direct-path
beamforming and a round robin TDMA scheduler. Every `--int` it writes one line of `traces.csv` and moves the
UE along its waypoints.

Command line built by the Python CLI (`ns3.run_simulation`):

| Argument | Value |
|----------|-------|
| `--path` | `<trace folder>/<ue>/<gnb>/` |
| `--gnb` | gNB index in `sc.txt` |
| `--seed` | `--seed` + UE index |
| `--int` | `--int` in microseconds |
| `--sc`, `--wp` | absolute paths (`--wp` omitted for a random walk) |
| `--simTime`, `--logging`, `--MaxPackets`, `--packetSize`, `--bitRate`, `--errorModel`, `--tolerance`, `--speed`, `--trayectoryTime` | the CLI options of the same name |

The program prints `Time elapsed:<t> Progress: <p>%` lines, which the CLI shows as the progress of every
process, and one `GNB_CONFIG` line per gNB with its installed position, power and antenna.

## Handover simulator

Dependencies go downwards only: `algorithms` uses `engine`, `network` and `inputs`; `engine` uses `network`
and `inputs`; nothing imports the CLI.

| Module (`handover_sim/`) | Role |
|--------|------|
| `__main__.py` | `python -m handover_sim`: calls `cli.main()` |
| `cli.py` | Arguments and YAML config, parameters.json, runs the registered algorithms |
| `ns3.py` | ns-3 paths, build, one process per UE-gNB pair and its progress |
| `inputs.py` | `sc.txt` parsing, FR1/FR2 of the gNBs, trace loading and per-interval columns |
| `console.py` | Terminal helpers (progress bar, frequency formatting) |
| `network/capacity.py` | Data rate of a bandwidth (4 bit/s/Hz) |
| `network/occupation.py` | gNB occupation, M/D/1 queueing delay and losses |
| `network/scoring.py` | SBGH cell score and scenario score |
| `engine/context.py` | `SimulationContext`, per-UE process pool (`run_per_ue`) |
| `engine/event_loop.py` | Per-UE loop of A3 and CHO: attachment, measurements, handover penalty, interval metrics |
| `engine/results.py` | `write_results`: gNB, ue-restricted and scenario results |
| `algorithms/__init__.py` | Registry of the algorithms (name to `simulate(ctx)`) |
| `algorithms/nr_events.py` | NR A3 entering and leaving conditions |
| `algorithms/a3.py` | 3GPP Rel-15 A3 |
| `algorithms/cho.py` | 3GPP Rel-16 CHO |
| `algorithms/sbgh.py` | SBGH and ideal SBGH |
| `algorithms/ddqn/agent.py` | `DQNAgent` (NumPy networks, experience replay, target network) |
| `algorithms/ddqn/environment.py` | Environment of the DDQN agents (state, actions, reward, traces) |
| `algorithms/ddqn/simulate.py` | Multi-agent DDQN training and evaluation |

[Handover algorithms](algorithms.md) describes each algorithm and how to add one.

## Limitations

- **One UE per ns-3 run.** The traces have no interference or load from other UEs. The load of each gNB is
  modelled afterwards in Python from the gNB capacity (`GNB_Bandwidth_Hz`): occupation, throughput scaling,
  M/D/1 delay and losses ([outputs](outputs.md#results-of-an-algorithm)).
- **No handover procedure in ns-3.** The UE never changes gNB inside ns-3; a handover costs the fixed latency
  penalty of `PENALTY_DICT` ([configuration](configuration.md#handover-penalty)). Handover failures and the
  signalling delay are not modelled.
- **Same route towards every gNB.** With waypoints, the runs of a UE share its seed and its `rand()` draws, so
  its route is the same in all of them and the traces of a UE can be combined interval by interval
  (checked on the 8 gNBs of the default scenario for two seeds, 10 s).
