# End-to-end Handover Simulator for 5G Heterogeneous Networks

[![DOI_CODE](https://zenodo.org/badge/DOI/10.5281/zenodo.15772613.svg)](https://doi.org/10.5281/zenodo.15772613)
[![DOI_PAPER](https://img.shields.io/badge/DOI-10.1109%2FOJCOMS.2025.3649168-green)](https://doi.org/10.1109/OJCOMS.2025.3649168)
[![Docker Image CI](https://github.com/gti-uvigo/5g-handover-sim/actions/workflows/docker-image.yml/badge.svg)](https://github.com/gti-uvigo/5g-handover-sim/actions/workflows/docker-image.yml)
[![Github Pages CI](https://github.com/gti-uvigo/5g-handover-sim/actions/workflows/pages/pages-build-deployment/badge.svg)](https://github.com/gti-uvigo/5g-handover-sim/actions/workflows/pages/pages-build-deployment)

Simulator to compare handover algorithms in a 5G heterogeneous network (FR1 macrocells and FR2 microcells).
It has two layers:

- **Network simulator** (`network-simulator/`, C++): [ns-3](https://www.nsnam.org/) 3.48 with
  [5G-LENA](https://5g-lena.cttc.es/) 5.1. One run per UE and gNB records what that UE would get from that
  gNB along its route: throughput, latency, losses and RSRP.
- **Handover simulator** (`handover-simulator/src/handover_sim/`, Python): replays those traces through each
  handover algorithm and models the load of every gNB.

ns-3 runs once; every algorithm reuses its traces. Algorithms:

| Name (`--algorithms`) | Algorithm |
|-----------------------|-----------|
| `3GPP_A3` | 3GPP Rel-15 handover on the A3 event (TS 38.331), with hysteresis, offset and time to trigger |
| `3GPP_REL16_CHO` | 3GPP Rel-16 conditional handover (CHO) |
| `SBGH`, `ideal-SBGH` | Score-based greedy handover, with one interval of decision delay and without it |
| `DDQN` | Multi-agent double deep Q-network, one agent per UE |

SBGH and the multi-agent DDQN are proposed in the paper in [Citation](#citation).

## Documentation

| Page | Contents |
|------|----------|
| [docs/architecture.md](docs/architecture.md) | Layers, data flow, modules, what one ns-3 run models, limitations |
| [docs/algorithms.md](docs/algorithms.md) | Each algorithm in detail, and how to add one |
| [docs/configuration.md](docs/configuration.md) | Every command line option, YAML files, `parameters.json`, handover penalty |
| [docs/scenario-format.md](docs/scenario-format.md) | `sc.txt` (area, bands, gNBs) and `wp.txt` (UE routes) |
| [docs/outputs.md](docs/outputs.md) | Trace and result files and their columns |

The same pages are published as a website built with Docusaurus (`website/`, deployed to GitHub Pages
by `.github/workflows/website.yml`). To browse it locally:

```bash
cd website
npm ci
npm start          # http://localhost:3000/5g-handover-sim/
```

## Installation

### Docker (recommended)

The image builds ns-3 3.48 with 5G-LENA 5.1 and installs the Python dependencies.

```bash
docker compose up -d --build      # build the image (long: ns-3 and 5G-LENA are compiled)
docker compose run simulator      # shell in /app
```

The ns-3 build uses 4 parallel jobs (`NS3_BUILD_JOBS` in `docker-compose.yml`) because each 5G-LENA
translation unit needs about 2 GB of memory and the build is killed by the OOM handler on Docker with little
memory. With more memory: `docker compose build --build-arg NS3_BUILD_JOBS=8`. Do not build two images at the
same time.

`docker-compose.yml` mounts only `handover-simulator/src`: traces and results written inside the container
stay in the container.

### Native

1. Install ns-3 3.48 and 5G-LENA 5.1 following the
   [5G-LENA guide](https://cttc-lena.gitlab.io/nr/html/index.html#getting-started), in a folder `ns-3-dev` at
   the root of this repository, and configure it with the optimized profile:
   ```bash
   cd ns-3-dev
   ./ns3 configure --build-profile=optimized
   ```
2. Link the network simulator into the ns-3 scratch folder:
   ```bash
   ln -s "$PWD/../network-simulator" scratch/network-simulator
   ```
3. Install the Python dependencies (NumPy, pandas, PyYAML):
   ```bash
   pip3 install -r ../handover-simulator/requirements.txt
   ```

The CLI builds `scratch/network-simulator/sim.cc` itself before running ns-3. Tested with Python 3.11 and 3.12.

## Running

From `handover-simulator/src` (the default paths of `sc.txt` and `wp.txt` are relative to it):

```bash
cd handover-simulator/src
python3 -m handover_sim                                    # 5 UEs, 10 s: ns-3 runs, then every algorithm
python3 -m handover_sim --trace ../traces/<run-folder>     # reuse the traces of an earlier run
python3 -m handover_sim --trace ../traces/<run-folder> --algorithms 3GPP_A3,SBGH --output /tmp/out
python3 -m handover_sim --help                             # every option
```

A new run writes its traces in `handover-simulator/traces/<YYYY-MM-DD_HH-MM-SS>/` and the results of each
algorithm in `results/<algorithm>/` inside it ([outputs](docs/outputs.md)). The most used options:

| Option | Default | Meaning |
|--------|---------|---------|
| `--nUEs`, `--simTime` | `5`, `10` | UEs and simulated seconds of a new ns-3 run |
| `--sc`, `--wp` | default files | [Scenario and waypoints files](docs/scenario-format.md); `--wp ""` for a random walk |
| `--seed`, `--run` | `1234`, `1` | ns-3 seed of UE i is `seed + i`; `--run` repeats the DDQN with independent random streams |
| `--Hys`, `--A3Offset`, `--ttt` | `5`, `3`, `0.1` | A3 and CHO parameters (dB, dB, s) |
| `--ddqn-weights DIR` | | Use trained DDQN agents instead of training them on the trace |
| `--config FILE` | | YAML file with any of the options |

The full list is in [docs/configuration.md](docs/configuration.md).

## Tests

```bash
cd handover-simulator
pip3 install -r requirements-dev.txt
python3 -m pytest
```

The tests that run the ns-3 binary (`tests/test_ns3_*.py`) are skipped unless it is found at
`/app/ns-3-dev/build/scratch/network-simulator/ns3*-sim-optimized` (inside the Docker image) or at the path
in `$NS3_SIM`.

## Project layout

```
5g-handover-sim/
├── dockerfile, docker-compose.yml
├── requirements.txt                  # Python packages of the Docker image
├── docs/                             # documentation (see above)
├── network-simulator/                # ns-3 program (GPL-2.0)
│   ├── sim.cc                        # main: command line, seeds, input files
│   ├── simulation.{h,cc}             # ns-3 / 5G-LENA network of one UE-gNB pair
│   ├── scenario.{h,cc}               # sc.txt reader, propagation scenarios
│   ├── waypoints.{h,cc}              # wp.txt reader, waypoint mobility
│   └── traces.{h,cc}                 # traces.csv and progress lines
└── handover-simulator/               # Python handover simulator (MIT)
    ├── requirements.txt, requirements-dev.txt
    ├── scenario/sc.txt               # default scenario
    ├── waypoints/wp.txt              # default UE routes
    ├── tests/
    └── src/handover_sim/             # python -m handover_sim
        ├── cli.py, ns3.py, inputs.py, console.py
        ├── network/                  # capacity, occupation (load model), SBGH score
        ├── engine/                   # context, A3/CHO event loop, result files
        └── algorithms/               # registry, a3, cho, sbgh, ddqn/
```

## License

- The **handover simulator** (`handover-simulator/`) is under the **MIT License**. The DDQN agent code is
  based on [PacktPublishing/Advanced-Deep-Learning-with-Keras](https://github.com/PacktPublishing/Advanced-Deep-Learning-with-Keras).
- The **network simulator** (`network-simulator/`) is under the **GNU General Public License v2 (GPL-2.0)**.
  It is based on code examples of [5G-LENA](https://5g-lena.cttc.es/).

## Citation

If you use this code in your research, please cite:

```bibtex
@ARTICLE{rua2026intelligent,
  author={Rúa-Estévez, José Manuel and Fondo-Ferreiro, Pablo and Gil-Castiñeira, Felipe and González-Castaño, Francisco Javier},
  journal={IEEE Open Journal of the Communications Society},
  title={Intelligent Handover Solutions for Heterogeneous B5G Cellular Networks: Proposals and Full-Stack Evaluation},
  year={2026},
  volume={7},
  pages={1--19},
  doi={10.1109/OJCOMS.2025.3649168}
}
```
