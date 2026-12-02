"""3GPP Rel.16 conditional handover (CHO, TS 38.331 5.3.5.13)."""
import logging

from handover_sim.algorithms.a3 import A3Decider, strongest
from handover_sim.engine.event_loop import event_simulation, simulate_event_ue


ALGORITHM = "3GPP_REL16_CHO"
# FR2 execution parameters of the paper (Table 6): hysFR2 = 6 dB, tttFR2 = 2 x ttt = 200 ms
DEFAULT_HYS_FR2 = 6.0
DEFAULT_TTT_FR2_FACTOR = 2.0
# maxNrofCondCells-r16 (TS 38.331 6.4)
MAX_COND_CELLS = 8


class CHODecider:
    """3GPP Rel-16 CHO (Conditional Handover), TS 38.331 5.3.5.13, as described in Sec. IV-A of the paper.

    Preparation: the source gNB configures the A3 event with the baseline parameters (Hys, A3Offset,
    TTT, per cell as in A3Decider). When it triggers for a neighbour, the network prepares that cell as a
    CHO candidate (at most MAX_COND_CELLS, the strongest first; the preparation latency is not modelled
    beyond one measurement period). Execution: the UE evaluates condEventA3 only for the candidates,
    from the measurement after the preparation (the conditional reconfiguration arrives after the
    measurement report), with the parameters of the candidate band (Hys, TTT for FR1; Hys_FR2, TTT_FR2
    for FR2). The condition must hold for all measurements during its TTT. The leaving condition does
    not remove a candidate: the network keeps it until the handover, which releases every candidate.
    When several candidates trigger together the UE picks the strongest one (UE implementation).
    """

    def __init__(self, user, Hys, A3Offset, NrMeasureInt, TTT, bands=None, Hys_FR2=None, TTT_FR2=None,
                 max_candidates=None):
        self.user = user
        self.bands = bands
        self.Hys, self.TTT = Hys, TTT
        # FR2 uses a higher hysteresis and a longer TTT to filter the faster mmWave fluctuations
        self.Hys_FR2 = DEFAULT_HYS_FR2 if Hys_FR2 is None else Hys_FR2
        self.TTT_FR2 = TTT * DEFAULT_TTT_FR2_FACTOR if TTT_FR2 is None else TTT_FR2
        self.max_candidates = MAX_COND_CELLS if max_candidates is None else max_candidates
        self.preparation = A3Decider(Hys, A3Offset, NrMeasureInt, TTT)
        self.execution = A3Decider(Hys, A3Offset, NrMeasureInt, TTT)
        self.execution.cell_params = self.cell_params
        self.candidates = []  # prepared cells, in order of preparation
        logging.info(f"UE {user} - preparation and FR1 execution: Hys={Hys}dB, TTT={TTT}s")
        logging.info(f"UE {user} - FR2 execution: Hys={self.Hys_FR2}dB, TTT={self.TTT_FR2}s")

    def band_of(self, gnb_id):
        return self.bands[gnb_id] if self.bands is not None else "FR1"

    def cell_params(self, gnb_id):
        """Hysteresis and TTT of the execution condition of this candidate."""
        return (self.Hys_FR2, self.TTT_FR2) if self.band_of(gnb_id) == "FR2" else (self.Hys, self.TTT)

    def decide(self, index, rsrp, serving_id):
        # execution: only the candidates prepared at earlier measurements
        triggered = self.execution.triggered(index, rsrp, serving_id, self.candidates)
        if triggered:
            target = strongest(triggered, rsrp, index)
            logging.info(f"UE {self.user}: Executing CHO: GNB {serving_id} -> GNB {target} ({self.band_of(target)})")
            return target
        # preparation: A3 reports of the cells that are not candidates yet
        others = [g for g in range(rsrp.shape[0]) if g != serving_id and g not in self.candidates]
        reported = self.preparation.triggered(index, rsrp, serving_id, others)
        for gnb_id in sorted(reported, key=lambda g: (-rsrp[g, index], g)):
            if len(self.candidates) >= self.max_candidates:
                break
            self.candidates.append(gnb_id)
            self.preparation.timers.pop(gnb_id, None)
            logging.info(f"UE {self.user}: GNB {gnb_id} ({self.band_of(gnb_id)}) prepared as CHO candidate")
        return None

    def reset(self):
        """Handover: the conditional configuration is released and the measurements restart."""
        self.preparation.reset()
        self.execution.reset()
        self.candidates = []


def make_decider(ctx, user):
    return CHODecider(user, ctx.Hys, ctx.A3Offset, ctx.NrMeasureInt, ctx.TTT, ctx.bands, ctx.hys_fr2, ctx.ttt_fr2)


simulate = event_simulation(make_decider)


def simulate_user(user=int, simDataframes=None, intervals=None, Hys=float, A3Offset=float,
                  NrMeasureInt=float, interval=float, DECISION_PARAMETER=str, TTT=float,
                  penalty_time=float, bands=None, packetSize=int, penalty_dict=None,
                  Hys_FR2=None, TTT_FR2=None):
    """3GPP Rel-16 CHO (Conditional Handover) for one UE (see CHODecider and simulate_event_ue)."""
    return simulate_event_ue(user, simDataframes[user], intervals, interval, NrMeasureInt, DECISION_PARAMETER,
                             penalty_time, penalty_dict,
                             CHODecider(user, Hys, A3Offset, NrMeasureInt, TTT, bands, Hys_FR2, TTT_FR2))
