"""A3 and CHO decisions against 3GPP TS 38.331 v16.22.0.

Event A3 (5.5.4.4): entering Mn + Ofn + Ocn - Hys > Mp + Ofp + Ocp + Off, leaving Mn + Ofn + Ocn + Hys <
Mp + Ofp + Ocp + Off (Ofn, Ocn, Ofp, Ocp = 0 here). Triggering (5.5.4.1): the entry condition must be
fulfilled for a cell "for all measurements ... taken during timeToTrigger", per cell (cellsTriggeredList).
CHO (5.3.5.13, paper Sec. IV-A): two stages. Preparation: the A3 event with the baseline parameters
(per cell, as above) makes the network prepare that cell as a candidate (at most maxNrofCondCells-r16 = 8).
Execution (5.3.5.13.4): the UE evaluates condEventA3 only for the candidates, from the measurement after
the preparation, with the parameters of the candidate band; the leaving condition only makes the event
"not fulfilled", candidates are removed by the network (here: only when the handover releases them).

Serving gNB 0, Off = 1 dB, Hys = 2 dB: entering Mn > Mp + 3, leaving Mn < Mp - 1; one measurement per
column, every 0.1 s. The measurement that detects the event is time 0 of the TTT.
"""
import logging

import numpy as np
import pytest

from handover_sim.algorithms.a3 import A3Decider
from handover_sim.algorithms.cho import CHODecider
from handover_sim.algorithms import nr_events

logging.disable(logging.CRITICAL)


def first_decision(decider, rsrp):
    rsrp = np.array(rsrp, dtype=float)
    for k in range(rsrp.shape[1]):
        target = decider.decide(k, rsrp, 0)
        if target is not None:
            return k, target
    return None


def a3(ttt):
    return A3Decider(2.0, 1.0, 0.1, ttt)


def cho(ttt, bands=None):
    return CHODecider(0, 2.0, 1.0, 0.1, ttt, bands)


def test_entering_condition_is_strict():
    assert nr_events.check_A3_event(best_rsrp=-77, connected_rsrp=-80, A3Offset=1, Hys=2) is False
    assert nr_events.check_A3_event(best_rsrp=-76.9, connected_rsrp=-80, A3Offset=1, Hys=2) is True


@pytest.mark.parametrize("make", [a3, cho])
def test_equality_never_enters(make):
    assert first_decision(make(0.0), [[-80] * 3, [-77] * 3]) is None


@pytest.mark.parametrize("make", [a3])
def test_hysteresis_zone_restarts_the_ttt(make):
    # gNB 1 enters at m0, is in the hysteresis zone (Mn = Mp + 1) at m1 and enters again from m2:
    # TTT 200 ms counted from m2 -> decision at m4
    rsrp = [[-80] * 6, [-76, -79, -76, -76, -76, -76]]
    assert first_decision(make(0.2), rsrp) == (4, 1)


@pytest.mark.parametrize("make", [a3])
def test_ttt_is_per_cell(make):
    # gNB 1 enters at m0 and drops into the hysteresis zone at m1, when gNB 2 enters for the first
    # time: gNB 2 starts its own TTT at m1 -> decision at m2 for TTT 100 ms
    rsrp = [[-80] * 4, [-76, -78, -78, -78], [-90, -75, -75, -75]]
    assert first_decision(make(0.1), rsrp) == (2, 2)


@pytest.mark.parametrize("make", [a3])
def test_cells_triggering_together_go_to_the_strongest(make):
    rsrp = [[-80] * 3, [-75] * 3, [-70] * 3]
    assert first_decision(make(0.1), rsrp) == (1, 2)


def test_cho_executes_one_ttt_after_the_preparation():
    # preparation A3 at m0-m1 (TTT 100 ms) -> candidate; execution evaluated from m2, TTT 100 ms -> m3
    rsrp = [[-80] * 6, [-75] * 6]
    assert first_decision(a3(0.1), rsrp) == (1, 1)
    assert first_decision(cho(0.1), rsrp) == (3, 1)


def test_cho_without_ttt_still_needs_the_next_measurement():
    # the conditional reconfiguration arrives after the measurement report
    assert first_decision(cho(0.0), [[-80] * 3, [-75] * 3]) == (1, 1)


def test_cho_preparation_restarts_in_the_hysteresis_zone():
    # entry at m0, hysteresis zone at m1, entry from m2: prepared at m4 (TTT 200 ms), executed at m7
    rsrp = [[-80] * 9, [-76, -79, -76, -76, -76, -76, -76, -76, -76]]
    assert first_decision(cho(0.2), rsrp) == (7, 1)


def test_cho_candidate_that_leaves_stays_configured():
    # prepared at m2 (TTT 200 ms), leaving condition at m3, entry again from m4: still a candidate, so
    # only the execution TTT runs (m4-m6). Removed and prepared again would give m9.
    rsrp = [[-80] * 12, [-76, -76, -76, -82] + [-70] * 8]
    assert first_decision(cho(0.2), rsrp) == (6, 1)


def test_cho_prepared_fr2_candidate_needs_its_execution_condition():
    # FR2 defaults (paper Table 6): Hys 6 dB, TTT 2 x TTT. Mn = Mp + 5 prepares the cell (> 3) but never
    # executes (> 7); Mn = Mp + 8: prepared at m1, execution TTT 200 ms from m2 -> m4
    assert first_decision(cho(0.1, ["FR1", "FR2"]), [[-80] * 10, [-75] * 10]) is None
    assert first_decision(cho(0.1, ["FR1", "FR1"]), [[-80] * 10, [-75] * 10]) == (3, 1)
    assert first_decision(cho(0.1, ["FR1", "FR2"]), [[-80] * 10, [-72] * 10]) == (4, 1)


def test_cho_cells_triggering_together_go_to_the_strongest():
    rsrp = [[-80] * 5, [-75] * 5, [-70] * 5]
    assert first_decision(cho(0.1), rsrp) == (3, 2)


def test_cho_executes_an_earlier_candidate_before_a_new_one():
    # gNB 1 prepared at m1; gNB 2 (stronger) enters at m2 and is prepared at m3: gNB 1 executes at m3
    rsrp = [[-80] * 6, [-75] * 6, [-90, -90, -70, -70, -70, -70]]
    assert first_decision(cho(0.1), rsrp) == (3, 1)


def test_cho_prepares_at_most_eight_candidates():
    # 10 neighbours enter together: the network prepares the 8 strongest
    rsrp = np.array([[-80.0] * 2] + [[-75.0 + g] * 2 for g in range(10)])
    d = cho(0.1)
    assert d.decide(0, rsrp, 0) is None and d.decide(1, rsrp, 0) is None
    assert sorted(d.candidates) == list(range(3, 11))


def test_cho_reset_after_handover_releases_the_candidates():
    rsrp = np.array([[-80.0] * 6, [-75.0] * 6])
    d = cho(0.1)
    assert d.decide(0, rsrp, 0) is None and d.decide(1, rsrp, 0) is None
    assert d.candidates == [1]
    d.reset()
    assert d.candidates == []
    assert [d.decide(k, rsrp, 0) for k in range(2, 6)] == [None, None, None, 1]


@pytest.mark.parametrize("make", [a3])
def test_reset_after_handover_forgets_the_timers(make):
    d = make(0.1)
    rsrp = np.array([[-80.0] * 3, [-75.0] * 3])
    assert d.decide(0, rsrp, 0) is None
    d.reset()
    assert d.decide(1, rsrp, 0) is None  # TTT restarts after the reset
    assert d.decide(2, rsrp, 0) == 1
