"""Runs the ns-3 simulation (one process per UE-gNB pair) that produces the traces."""
import glob
import logging
import multiprocessing
import os
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import datetime

from handover_sim.console import clear_terminal, format_frequency
from handover_sim.inputs import frequency_range


@dataclass
class Ns3Paths:
    ns3_dir: str
    executable: str
    simulation_dir: str
    simulation_exec: str
    sim_src_folder: str
    sim_src_main_file: str
    traces_dir: str

    @classmethod
    def locate(cls, src_dir):
        """Paths from handover-simulator/src: ns-3-dev is at the repo root, traces in handover-simulator/traces."""
        directories = src_dir.split(os.sep)
        root_folder_path = os.sep.join(directories[:-2])
        traces_dir = os.path.join(os.sep.join(directories[:-1]) + "/", "traces")
        ns3_dir = os.path.join(root_folder_path + "/", "ns-3-dev/")
        simulation_dir = os.path.join(ns3_dir, "build/scratch/network-simulator/")
        # The binary name is prefixed with the ns-3 version (e.g. ns3.48-sim-optimized),
        # so it is resolved at runtime instead of being hardcoded.
        simulation_exec = os.path.join(simulation_dir, "ns3.48-sim-optimized")
        if not os.path.exists(simulation_exec):
            candidates = glob.glob(os.path.join(simulation_dir, "ns3*-sim-optimized"))
            if candidates:
                simulation_exec = candidates[0]
        sim_src_folder = os.path.join("", "scratch/network-simulator")
        return cls(ns3_dir=ns3_dir, executable=os.path.join(ns3_dir, "ns3"), simulation_dir=simulation_dir,
                   simulation_exec=simulation_exec, sim_src_folder=sim_src_folder,
                   sim_src_main_file=os.path.join(sim_src_folder, "sim.cc"), traces_dir=traces_dir)


@dataclass
class Ns3Options:
    """Command line of sim.cc shared by every UE-gNB process."""
    debug: int
    simTime: float
    sc: str
    max_packets: int
    packetSize: int
    bitRate: float
    seed: int
    interval: float
    errorModel: str
    tolerance: float
    speed: float
    trayectoryTime: float
    wp: str = None


def new_trace_folder(traces_dir):
    """traces_dir/<YYYY-MM-DD_HH-MM-SS>, created (with traces_dir) if missing."""
    if not os.path.exists(traces_dir):
        os.makedirs(traces_dir)
    else:
        print('{} already exists'.format(traces_dir))
    traces_sim_folder = os.path.join(traces_dir, datetime.now().strftime("%Y-%m-%d_%H-%M-%S"))
    if os.path.exists(traces_sim_folder):
        print('{} already exists', traces_sim_folder)
    else:
        try:
            os.makedirs(traces_sim_folder)
        except OSError:
            print('Failed to create {}'.format(traces_sim_folder))
    return traces_sim_folder


def build_simulation(paths):
    """./ns3 build of sim.cc; a failed build raises (it would leave the binary of the previous build)."""
    command = [paths.executable, "build", paths.sim_src_main_file]
    logging.info("Building simulation")
    process = subprocess.Popen(command, stdout=subprocess.PIPE)
    for line in process.stdout:
        logging.info(line.rstrip())
    if process.wait() != 0:
        raise RuntimeError(f"ns-3 build failed (exit code {process.returncode}): {' '.join(command)}")


def run_simulation(ue, gnb, paths, options, traces_sim_folder, processes_state):
    """One ns-3 process: the trace of UE ue towards gNB gnb; its progress goes to processes_state[ue][gnb]."""
    nodeSeed = options.seed + ue  # Each node has a different seed
    traces_folder = os.path.join(traces_sim_folder, str(ue) + "/" + str(gnb) + "/")

    if not os.path.exists(traces_folder):
        try:
            os.makedirs(traces_folder)
            logging.debug(f'Created {traces_folder}')
        except OSError:
            logging.debug(f'Failed to create {traces_folder}')
    else:
        logging.debug(f'{traces_folder} already exists')
    command = [
        paths.simulation_exec,
        f"--path={traces_folder}",
        f"--logging={options.debug}",
        f"--simTime={options.simTime}",
        f"--gnb={gnb}",
        f"--sc={options.sc}",
        f"--MaxPackets={options.max_packets}",
        f"--packetSize={options.packetSize}",
        f"--bitRate={options.bitRate}",
        f"--seed={nodeSeed}",
        f"--int={int(options.interval*1e6)}",
        f"--errorModel={options.errorModel}",
        f"--tolerance={options.tolerance}",
        f"--speed={options.speed}",
        f"--trayectoryTime={options.trayectoryTime}",
        ]
    if options.wp is not None:
        print(f"Using waypoints file: {options.wp}")
        command.append(f"--wp={options.wp}")

    print(command)
    time.sleep(10)
    process = subprocess.Popen(command, stdout=subprocess.PIPE)
    logging.info(f"Started NS3 simulation for gNodeB {gnb}")
    time_elapsed = 0
    for line in process.stdout:
        line_str = line.decode("utf-8").rstrip()
        if line_str.startswith("Time"):
            time_index = line_str.index("Time elapsed:") + len("Time elapsed:")
            end_time_index = line_str.index("Progress:")
            progress_index = line_str.index("Progress:") + len("Progress:")
            time_elapsed = line_str[time_index:end_time_index].strip()
            progress_percentage = line_str[progress_index:-1].strip()
            processes_state[ue][gnb] = {"t": time_elapsed, "p": progress_percentage}

    process.wait()
    retCode = process.returncode
    processes_state[ue][gnb] = {"t": time_elapsed, "p": retCode if retCode != 0 else "100"}


def print_status(scenario, options, nGnb, cpu_threads_count, processes_state):
    print("Number of CPU threads:", cpu_threads_count)
    print("Simulation Parameters:")
    scenario_dimensions = scenario['scenario_dimensions']
    print("Scenario Dimensions:")
    print(f"  - Min X: {scenario_dimensions['min_x']}")
    print(f"  - Min Y: {scenario_dimensions['min_y']}")
    print(f"  - Max X: {scenario_dimensions['max_x']}")
    print(f"  - Max Y: {scenario_dimensions['max_y']}")
    for i, band in enumerate(scenario['bands'], 1):
        print(f"Band {i}:")
        print(f"  - Band ID: {band['Band_ID']}")
        print(f"  - Central Frequency: {format_frequency(band['Central_Frequency_Hz'])}")
        print(f"  - Bandwidth: {format_frequency(band['User_Bandwidth_Hz'])}")
        print(f"  - Type: {frequency_range(band['Central_Frequency_Hz'])}")
    print(f"- Logging: {'Enabled' if options.debug else 'Disabled'}")
    print(f"- Simulation Time: {options.simTime} seconds")
    print(f"- Number of gNodeBs: {nGnb}")

    output = ""
    for ue, ue_info in processes_state.items():
        for gnb, process_info in ue_info.items():
            if process_info['p'] != "100":
                output += f"[Node {ue}] Process {gnb}: Time elapsed: {process_info['t']}, Progress: {process_info['p']}%\n"
            else:
                output += f"[Node {ue}] Process {gnb}: Finished \n"
                output += "\r"
    print(output)


def run_simulations(paths, options, scenario, nUEs, nGnb, traces_sim_folder):
    """Build sim.cc, then run every UE-gNB pair in a thread pool, showing the progress until all finish."""
    processes_state = {ue: {gnb: {"t": 0, "p": 0} for gnb in range(nGnb)} for ue in range(nUEs)}
    cpu_threads_count = multiprocessing.cpu_count()
    if options.debug:
        print("NS3 Dir: ", paths.ns3_dir)
        print("NS3 Executable: ", paths.executable)
        print("NS3 Simulation Dir: ", paths.simulation_dir)
        print("NS3 Simulation Executable: ", paths.simulation_exec)
        print("NS3 Simulation Src Folder: ", paths.sim_src_folder)
        print("NS3 Simulation Src Main File: ", paths.sim_src_main_file)
    build_simulation(paths)

    executor = ThreadPoolExecutor(max_workers=cpu_threads_count)
    processes = [executor.submit(run_simulation, ue, gnb, paths, options, traces_sim_folder, processes_state)
                 for ue in range(nUEs) for gnb in range(nGnb)]
    while any(not process.done() for process in processes):
        print_status(scenario, options, nGnb, cpu_threads_count, processes_state)
        time.sleep(2)
        clear_terminal()
    executor.shutdown(wait=True)
    for process in processes:
        process.result()  # re-raises an exception of run_simulation (e.g. a missing binary)
    failed = [f"UE {ue} gNB {gnb} (exit code {state['p']})" for ue, row in processes_state.items()
              for gnb, state in row.items() if state["p"] != "100"]
    if failed:
        raise RuntimeError(f"ns-3 simulations failed, traces in {traces_sim_folder}: " + ", ".join(failed))
    print("NS3 simulations finished")
