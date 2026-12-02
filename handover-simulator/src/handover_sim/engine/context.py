"""What every handover algorithm receives (SimulationContext) and how per-UE work is spread over processes."""
import dataclasses
import logging
import multiprocessing as mp
from dataclasses import dataclass
from typing import Any

DECISION_PARAMETER = "Rsrp"


@dataclass
class SimulationContext:
    """Everything a handover algorithm needs, built once by the CLI and shared by all of them."""
    nUEs: int
    nGnbs: int
    interval: float
    intervals: Any
    simDataframes: Any  # simDataframes[ue][gnb]: trace of the UE towards the gNB
    scenario: dict
    output_folder: str
    packetSize: int = 1000
    penalty_dict: dict = None
    penalty_time: float = 0.1
    bands: list = None  # "FR1" / "FR2" of every gNB
    decision_parameter: str = "Rsrp"
    Hys: float = 5.0
    A3Offset: float = 3.0
    NrMeasureInt: float = 0.1
    TTT: float = 0.1
    hys_fr2: float = None  # CHO: None = paper default
    ttt_fr2: float = None
    alpha: float = 5000.0
    beta: float = 1000.0
    seed: int = 1234
    run: int = 1
    workers: int = None
    ddqn_weights: str = None
    ddqn_episodes: int = None
    ddqn_online_replay_every: int = 100
    debug: Any = False


def run_per_ue(fn, ctx, *args):
    """Run fn(ue, ue_ctx, *args) for every UE in a process pool and return the results ordered by UE id.

    ue_ctx is ctx with simDataframes reduced to {ue: traces of that UE} (still indexed as
    simDataframes[ue]), so each task only carries its own traces. fn and args must be picklable.
    The result does not depend on the pool size (ctx.workers, default: CPU count).
    """
    with mp.Pool(ctx.workers or mp.cpu_count()) as pool:
        tasks = [pool.apply_async(fn, args=(ue, dataclasses.replace(ctx, simDataframes={ue: ctx.simDataframes[ue]}))
                                  + args) for ue in range(ctx.nUEs)]
        results = []
        for ue, task in enumerate(tasks):
            logging.info(f"UE {ue} started")
            results.append(task.get())
            logging.info(f"UE {ue} finished")
    return results
