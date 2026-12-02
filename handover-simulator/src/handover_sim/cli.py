"""Command line of the simulator: runs ns-3 (or reuses a trace), then the selected handover algorithms."""
import argparse
import json
import logging.config
import os
import warnings

import yaml

from handover_sim.algorithms import REGISTRY
from handover_sim.engine import results
from handover_sim.engine.context import DECISION_PARAMETER, SimulationContext
from handover_sim.inputs import (PARAMETERS_FILE_NAME, add_diff_columns, gnb_frequency_ranges, load_dataframes,
                                 parse_scenario_file)
from handover_sim.ns3 import Ns3Options, Ns3Paths, new_trace_folder, run_simulations

SRC_DIR = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))
# Penalty of a handover on the serving gNB metrics
PENALTY_DICT = {"Latency": 0.020}


def build_parser():
    parser = argparse.ArgumentParser(description="NS3 simulation parameters")
    parser.add_argument("--logging", type=int, default=False,
                        help="If set to 1, log components will be enabled. (Default: 0)")
    parser.add_argument('--config', type=str, help='Path to a YAML configuration file')
    parser.add_argument("--simTime", type=float, default=10,
                        help="The simulation time in seconds. If it is 0, the simulation time will be calculated from the waypoints.")
    parser.add_argument('--trace', type=str,
                        help='Path to previous simulation trace. If it is provided the simulator is going to use previous traces to perform the high level simulation.')
    parser.add_argument("--speed", type=float, default=10.0, help="The speed of the UEs in m/s.")
    parser.add_argument("--trayectoryTime", type=float, default=5.0, help="The time for the trayectory in seconds.")
    parser.add_argument("--MaxPackets", type=int, default=0, help="The maximum number of packets.")
    parser.add_argument("--packetSize", type=int, default=1000, help="Packet size in bytes.")
    parser.add_argument("--bitRate", type=int, default=380e6, help="Bitrate in bits/s.")
    parser.add_argument("--gnb", type=int, default=0, help="Selected g-nodeB for this simulation")
    parser.add_argument("--seed", type=int, default=1234, help="Random number generator seed")
    parser.add_argument("--nUEs", type=int, default=5, help="The number of UEs in the environment.")
    parser.add_argument("--int", type=float, default=0.1, help="The sample time interval in seconds.")
    parser.add_argument("--errorModel", default="ns3::NrEesmCcT1",
                        help="Error model type: ns3::NrEesmCcT1, ns3::NrEesmCcT2, ns3::NrEesmIrT1, ns3::NrEesmIrT2, ns3::NrLteMiErrorModel")
    parser.add_argument("--sc", type=str, default="../../handover-simulator/scenario/sc.txt",
                        help="Scenario definition filename")
    parser.add_argument("--tolerance", type=float, default=1, help="The tolerance for the mobility simulation.")
    parser.add_argument("--Hys", type=float, default=5, help="Hysterisis for NR Measurement Event in dBm")
    parser.add_argument("--NrMeasureInt", type=float, default=0.1, help="Interval for NR Measurement Event in seconds")
    parser.add_argument("--A3Offset", type=float, default=3, help="A3 NR Measurement Event offset in dBm")
    parser.add_argument("--ttt", type=float, default=0.1, help="Time to trigger for NR Measurement Event in seconds")
    parser.add_argument("--HOInterval", type=float, default=0.1, help="Handover interval in seconds")
    parser.add_argument("--alpha", type=float, default=5000.0, help="Alpha parameter for the scoring function")
    parser.add_argument("--beta", type=float, default=1000.0, help="Beta parameter for the scoring function")
    parser.add_argument("--wp", type=str, default="../../handover-simulator/waypoints/wp.txt",
                        help="Path to the waypoints file")
    parser.add_argument("--algorithms", type=str, default=",".join(REGISTRY),
                        help=f"Comma-separated handover algorithms to run (default: all). Choices: {', '.join(REGISTRY)}")
    parser.add_argument("--ddqn-weights", type=str, default=None,
                        help="Folder with pre-trained DDQN agents (agent_<i>_{policy,target}.npz); UE i uses agent i mod n. "
                             "Without it the agents are trained offline on the given trace first.")
    parser.add_argument("--ddqn-train-only", type=str, default=None,
                        help="Only train the DDQN agents offline on the given trace and save them in this folder.")
    parser.add_argument("--output", type=str, default=None,
                        help="With --trace: write results/<algorithm>/ under this folder instead of the trace folder "
                             "(parameters.json is copied there).")
    parser.add_argument("--workers", type=int, default=None,
                        help="Processes of the A3/CHO per-UE pool (default: CPU count; each holds a copy of the traces)")
    # a string default goes through type=int, so a bad $RUN is a usage error, not a traceback
    parser.add_argument("--run", type=int, default=os.environ.get("RUN", "1"),
                        help="Repetition index of the DDQN random streams (default: $RUN or 1); runs with the same "
                             "--seed and different --run are independent repetitions")
    parser.add_argument("--ddqn-episodes", type=int, default=None,
                        help="Offline DDQN training episodes (default: 900, as in the paper)")
    parser.add_argument("--ddqn-online-replay-every", type=int, default=100,
                        help="Intervals between two replays of the online learning of the DDQN evaluation "
                             "(default: 100, as in the paper); 0 freezes the pre-trained agents")
    return parser


def parse_args(argv=None):
    """(args, explicit): explicit holds the options given on the command line or in the --config YAML,
    which win over parameters.json of a --trace."""
    parser = build_parser()
    args = parser.parse_args(argv)

    # a second parse with the defaults suppressed leaves only the options that were given
    for action in parser._actions:
        action.default = argparse.SUPPRESS
    explicit = set(vars(parser.parse_args(argv)))

    if args.config:
        with open(args.config, 'r') as file:
            config = yaml.safe_load(file)
        for key, value in config.items():
            if hasattr(args, key):
                setattr(args, key, value)
                explicit.add(key)
    # checked after the YAML merge, so the config file gets the same checks as the command line
    if isinstance(args.algorithms, str):
        args.algorithms = [a.strip() for a in args.algorithms.split(",") if a.strip()]
    if args.trace is not None and not str(args.trace).strip():
        parser.error("--trace is empty (an empty value would start new ns-3 simulations)")
    unknown = sorted(set(args.algorithms) - set(REGISTRY))
    if unknown:
        parser.error(f"unknown algorithms: {unknown}")
    if args.ddqn_online_replay_every < 0:
        parser.error("--ddqn-online-replay-every must be >= 0")
    return args, explicit


def parameters_from_args(args):
    """What parameters.json records for a new ns-3 run."""
    return {
        "debug": args.logging,
        "simTime": args.simTime,
        "max_packets": args.MaxPackets,
        "seed": args.seed,
        "nUEs": args.nUEs,
        "interval": args.int,
        "errorModel": args.errorModel,
        "tolerance": args.tolerance,
        "Hys": args.Hys,
        "NrMeasureInt": args.NrMeasureInt,
        "A3Offset": args.A3Offset,
        "packetSize": args.packetSize,
        "bitRate": args.bitRate,
        "timeToTrigger": args.ttt,
        "speed": args.speed,
        "trayectoryTime": args.trayectoryTime,
    }


def parameters_from_trace(trace, args, explicit):
    """parameters.json of a trace; the handover options typed explicitly replace the recorded ones, so the
    parameters.json written with --output records what was actually used."""
    with open(os.path.join(trace, PARAMETERS_FILE_NAME), 'r') as jsonfile:
        parameters = json.load(jsonfile)
    for key in ("Hys", "NrMeasureInt", "A3Offset"):
        if key in explicit:
            parameters[key] = getattr(args, key)
    if "ttt" in explicit or "timeToTrigger" not in parameters:
        parameters["timeToTrigger"] = args.ttt
    return parameters


def main(argv=None):
    warnings.filterwarnings("ignore")
    logging.config.fileConfig(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'logging.conf'))
    args, explicit = parse_args(argv)
    wp = os.path.abspath(args.wp) if args.wp else None

    sc = os.path.abspath(args.sc)
    print(f"Scenario file: {sc}")
    scenario = parse_scenario_file(sc)
    nGnb = len(scenario["gnbs"])
    bands = gnb_frequency_ranges(scenario)

    if not args.trace:
        paths = Ns3Paths.locate(SRC_DIR)
        traces_sim_folder = new_trace_folder(paths.traces_dir)
        options = Ns3Options(debug=args.logging, simTime=args.simTime, sc=sc, max_packets=args.MaxPackets,
                             packetSize=args.packetSize, bitRate=args.bitRate, seed=args.seed, interval=args.int,
                             errorModel=args.errorModel, tolerance=args.tolerance, speed=args.speed,
                             trayectoryTime=args.trayectoryTime, wp=wp)
        run_simulations(paths, options, scenario, args.nUEs, nGnb, traces_sim_folder)
        parameters = parameters_from_args(args)
        with open(traces_sim_folder + "/" + PARAMETERS_FILE_NAME, 'w') as jsonfile:
            json.dump(parameters, jsonfile, indent=4)
    else:
        traces_sim_folder = args.trace
        print(f"Trace file provided: {traces_sim_folder}")
        parameters = parameters_from_trace(traces_sim_folder, args, explicit)

    nUEs, interval = parameters["nUEs"], parameters["interval"]
    simDataframes = load_dataframes(traces_sim_folder, nUEs, nGnb)
    intervals = simDataframes[0][0]['Time'].unique()
    add_diff_columns(simDataframes, interval)

    output_folder = traces_sim_folder
    if args.trace and args.output:
        output_folder = os.path.abspath(args.output)
        os.makedirs(output_folder, exist_ok=True)
        with open(os.path.join(output_folder, PARAMETERS_FILE_NAME), 'w') as jsonfile:
            json.dump(parameters, jsonfile, indent=4)

    # The seed of the handover simulation is the --seed option, not the seed of the ns-3 traces
    # stored in parameters.json: the trace files already fix the radio side of the run.
    if args.ddqn_train_only:
        # imported at call time: only DDQN needs it
        from handover_sim.algorithms.ddqn.simulate import train_ddqn_agents
        train_ddqn_agents(nUEs, nGnb, interval, simDataframes, intervals, scenario, parameters["packetSize"],
                          PENALTY_DICT, args.HOInterval, args.seed, args.ddqn_train_only,
                          episodes=args.ddqn_episodes, run=args.run)
        return
    ctx = SimulationContext(
        nUEs=nUEs, nGnbs=nGnb, interval=interval, intervals=intervals, simDataframes=simDataframes,
        scenario=scenario, output_folder=output_folder, packetSize=parameters["packetSize"],
        penalty_dict=PENALTY_DICT, penalty_time=args.HOInterval, bands=bands,
        decision_parameter=DECISION_PARAMETER, Hys=parameters["Hys"], A3Offset=parameters["A3Offset"],
        NrMeasureInt=parameters["NrMeasureInt"], TTT=parameters["timeToTrigger"], alpha=args.alpha,
        beta=args.beta, seed=args.seed, run=args.run, workers=args.workers, ddqn_weights=args.ddqn_weights,
        ddqn_episodes=args.ddqn_episodes, ddqn_online_replay_every=args.ddqn_online_replay_every,
        debug=parameters["debug"])
    # fixed run order, whatever the order of --algorithms; write_results through the module so tests can patch it
    for name, simulate in REGISTRY.items():
        if name in args.algorithms:
            results.write_results(ctx, name, simulate(ctx))
