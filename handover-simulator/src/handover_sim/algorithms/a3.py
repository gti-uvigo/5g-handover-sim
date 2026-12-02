"""3GPP Rel.15 A3 handover (TS 38.331 5.5.4.4)."""
import logging

from handover_sim.algorithms.nr_events import check_A3_event
from handover_sim.engine.event_loop import TIME_EPS, event_simulation, simulate_event_ue


ALGORITHM = "3GPP_A3"


def strongest(cells, rsrp, index):
    """Strongest cell at this measurement (lowest id on ties)."""
    return max(cells, key=lambda g: (rsrp[g, index], -g))


class A3Decider:
    """3GPP Rel-15 A3 event based decision (TS 38.331 5.5.4.1 and 5.5.4.4).

    Every NrMeasureInt each neighbour is checked against the serving gNB with the entering condition
    A3-1. Each neighbour has its own TTT timer (cellsTriggeredList is per cell): it starts at the
    measurement that detects the event (time 0) and restarts whenever a measurement does not fulfil
    the entering condition, since the condition must hold for all measurements taken during the TTT.
    When the TTT of one or more neighbours completes, the handover goes to the strongest of them
    (the network decides on the reported cells).
    """

    def __init__(self, Hys, A3Offset, NrMeasureInt, TTT):
        self.Hys = Hys
        self.A3Offset = A3Offset
        self.NrMeasureInt = NrMeasureInt
        self.TTT = TTT
        self.timers = {}  # neighbour gNB id -> time the entering condition has held

    def cell_params(self, gnb_id):
        """Hysteresis and TTT of the event for this neighbour."""
        return self.Hys, self.TTT

    def triggered(self, index, rsrp, serving_id, cells):
        """Cells of `cells` whose entering condition has held during their whole TTT at this measurement."""
        serving_rsrp = rsrp[serving_id, index]
        done = []
        for gnb_id in cells:
            hys, ttt = self.cell_params(gnb_id)
            if not check_A3_event(rsrp[gnb_id, index], serving_rsrp, self.A3Offset, hys):
                self.timers.pop(gnb_id, None)
                continue
            # the measurement that detects the event counts as time 0 of the TTT
            self.timers[gnb_id] = self.timers[gnb_id] + self.NrMeasureInt if gnb_id in self.timers else 0
            if self.timers[gnb_id] >= ttt - TIME_EPS:
                done.append(gnb_id)
        return done

    def decide(self, index, rsrp, serving_id):
        neighbours = [g for g in range(rsrp.shape[0]) if g != serving_id]
        triggered = self.triggered(index, rsrp, serving_id, neighbours)
        if not triggered:
            return None
        target = strongest(triggered, rsrp, index)
        logging.info(f"A3 event detected. Handover from GNB {serving_id} to GNB {target}")
        return target

    def reset(self):
        self.timers = {}


def make_decider(ctx, user):
    return A3Decider(ctx.Hys, ctx.A3Offset, ctx.NrMeasureInt, ctx.TTT)


simulate = event_simulation(make_decider)


def simulate_user(user=int,simDataframes=None, intervals=None, Hys=float, A3Offset=float, NrMeasureInt=float, interval=float, DECISION_PARAMETER=str, TTT=float, penalty_time=float, bands=None, packetSize=int, penalty_dict=None):
    """3GPP Rel-15 A3 event based handover for one UE (see A3Decider and simulate_event_ue)."""
    return simulate_event_ue(user, simDataframes[user], intervals, interval, NrMeasureInt, DECISION_PARAMETER,
                             penalty_time, penalty_dict, A3Decider(Hys, A3Offset, NrMeasureInt, TTT))
