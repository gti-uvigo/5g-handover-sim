# Scenario and waypoints files

Both files are read by the ns-3 program (`network-simulator/scenario.cc`, `waypoints.cc`); the scenario file
is also read by the Python CLI (`handover_sim/inputs.py`). In both, lines starting with `#` and empty lines
are ignored. Comments at the end of a line are not allowed.

## Scenario file (`sc.txt`)

Default: `handover-simulator/scenario/sc.txt`, option `--sc`.

```
# MinX MaxX MinY MaxY
!-400 400 -200 200

# Band_ID Central_Frequency_Hz User_Bandwidth_Hz GNB_Bandwidth_Hz
*0 3.5e9 20e6 400e6
*1 28e9 100e6 400e6

# GNB_ID X Y Z Band_ID Tx_Power_dBm Type
0 -200.0 50.0 3.0 1 23.0 I
1 -200 -50.0 3.0 1 23.0 I
2 0.0 50.0 3.0 1 23.0 I
3 0.0 -50.0 3.0 1 23.0 I
4 200.0 50.0 3.0 1 23.0 I
5 200 -50.0 3.0 1 23.0 I
6 0 150.0 20.0 0 53.0 H
7 0 -150.0 20.0 0 53.0 H
```

This is the default file: six 28 GHz microcells at 3 m and two 3.5 GHz macrocells at 20 m in an 800 m x 400 m
area.

### Area: `!MinX MaxX MinY MaxY`

Limits of the area in metres, separated by single spaces and with no space after `!`. They bound the
random walk mobility (`--wp ""`).

### Bands: `*Band_ID Central_Frequency_Hz User_Bandwidth_Hz GNB_Bandwidth_Hz`

| Field | Meaning |
|-------|---------|
| `Band_ID` | 0, 1, ... in the order of the file (ns-3 stops otherwise) |
| `Central_Frequency_Hz` | Carrier frequency; FR1 is 0.41 to 7.125 GHz, FR2 24.25 to 52.6 GHz (CHO uses the FR2 parameters for FR2 cells) |
| `User_Bandwidth_Hz` | Bandwidth of the ns-3 channel of every gNB of the band. Each ns-3 run carries a single UE, so this is the bandwidth one UE gets; the SBGH score and admission also use it |
| `GNB_Bandwidth_Hz` | Used only in Python: capacity of a gNB of the band, 4 bit/s/Hz x this value, for the occupation model ([outputs](outputs.md)), the SBGH admission and the DDQN environment |

### gNBs: `GNB_ID X Y Z Band_ID Tx_Power_dBm Type`

| Field | Meaning |
|-------|---------|
| `GNB_ID` | 0, 1, ... in the order of the file: the gNB index used by ns-3 (`--gnb`), the trace folders and the results |
| `X`, `Y`, `Z` | Position (m) |
| `Band_ID` | Band of the gNB |
| `Tx_Power_dBm` | Transmission power (dBm) |
| `Type` | Antenna element of its 8 x 8 array: `I` isotropic, `H` 3GPP element (`ns3::ThreeGppAntennaModel`) |

The UE has a 2 x 4 array of isotropic elements. Every ns-3 run prints one `GNB_CONFIG` line per gNB with the
position, power and antenna read back from the installed objects; `tests/test_ns3_geometry.py` checks them
against `sc.txt`.

## Waypoints file (`wp.txt`)

Default: `handover-simulator/waypoints/wp.txt`, option `--wp`. With `--wp ""` the UE does a random walk inside
the area instead (`--speed`, `--trayectoryTime`).

```
WAYPOINTS
0 -200 200 1.5
1 -200 0 1.5
2 -200 -200 1.5
3 0 0 1.5
4 200 0 1.5
5 200 200 1.5
6 200 -200 1.5

SPAWN_POINTS
0
2
5
6

LEGAL_PATHS
# from to waypoints of the path (the last one is "to")
0 2 1 2
0 5 1 3 4 5
0 6 1 3 4 6
2 0 1 0
2 5 1 3 4 5
2 6 1 3 4 6
5 0 4 3 1 0
5 2 4 3 1 2
5 6 4 6
6 0 4 3 1 0
6 2 4 3 1 2
6 5 4 5

SPEED_INTERVAL
1 2
```

| Section | Lines | Meaning |
|---------|-------|---------|
| `WAYPOINTS` | `id x y z` | Points in metres; ids 0, 1, ... in the order of the file |
| `SPAWN_POINTS` | `id` | Waypoints where a UE starts and ends a path; at least 2 different ones |
| `LEGAL_PATHS` | `from to id id ...` | Path from spawn point `from` to spawn point `to` through the listed waypoints |
| `SPEED_INTERVAL` | `min max` | UE speed range (m/s) |

Movement (`WaypointWalker`): the UE starts at a random spawn point, picks a random other spawn point and
follows the legal path to it, then picks the next one, and so on. At every interval its velocity points to
the next waypoint with a new random speed in `SPEED_INTERVAL`; a waypoint is reached when the UE is within
`--tolerance` metres. The draws use `rand()` seeded with the seed of the UE (`--seed` + UE index), so the
UE follows the same route towards every gNB. A missing legal path stops the run.
