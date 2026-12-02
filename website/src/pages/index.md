---
title: 5G Handover Simulator
description: End-to-end simulator to compare handover algorithms in 5G heterogeneous networks.
hide_table_of_contents: true
---

# 5G Handover Simulator

Simulator to compare handover algorithms in a 5G heterogeneous network (FR1 macrocells and FR2 microcells).
It has two layers:

- **Network simulator** (C++, [ns-3](https://www.nsnam.org/) 3.48 with [5G-LENA](https://5g-lena.cttc.es/) 5.1):
  one run per UE and gNB records what that UE would get from that gNB along its route: throughput, latency,
  losses and RSRP.
- **Handover simulator** (Python): replays those traces through each handover algorithm and models the load
  of every gNB.

ns-3 runs once; every algorithm reuses its traces.

## Algorithms

| Name (`--algorithms`) | Algorithm |
|-----------------------|-----------|
| `3GPP_A3` | 3GPP Rel-15 handover on the A3 event (TS 38.331), with hysteresis, offset and time to trigger |
| `3GPP_REL16_CHO` | 3GPP Rel-16 conditional handover (CHO) |
| `SBGH`, `ideal-SBGH` | Score-based greedy handover, with one interval of decision delay and without it |
| `DDQN` | Multi-agent double deep Q-network, one agent per UE |

## Quick start

With the Docker image of the repository (ns-3, 5G-LENA and the Python dependencies installed):

```bash
docker compose up -d --build
docker compose run simulator
cd handover-simulator/src
python3 -m handover_sim                                  # 5 UEs, 10 s: ns-3 runs, then every algorithm
python3 -m handover_sim --trace ../traces/<run-folder>   # reuse the traces of an earlier run
```

## Documentation

- [Architecture](/docs/architecture): layers, data flow, what one ns-3 run models, limitations
- [Handover algorithms](/docs/algorithms): each algorithm in detail, and how to add one
- [Configuration](/docs/configuration): every command line option, YAML files, `parameters.json`
- [Scenario and waypoints files](/docs/scenario-format): `sc.txt` (area, bands, gNBs) and `wp.txt` (UE routes)
- [Outputs](/docs/outputs): trace and result files and their columns

## Citation

J. M. Rúa-Estévez, P. Fondo-Ferreiro, F. Gil-Castiñeira, F. J. González-Castaño, "Intelligent Handover
Solutions for Heterogeneous B5G Cellular Networks: Proposals and Full-Stack Evaluation", *IEEE Open Journal
of the Communications Society*, vol. 7, pp. 1-19, 2026,
[doi:10.1109/OJCOMS.2025.3649168](https://doi.org/10.1109/OJCOMS.2025.3649168).
