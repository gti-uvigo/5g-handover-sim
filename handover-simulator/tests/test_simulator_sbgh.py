from conftest import make_full_trace
from handover_sim.algorithms import sbgh


def test_candidate_gnb_must_fit_one_more_ue_as_eq_11(scenario):
    # Band 0 has 20 MHz per gNB and 5 MHz per UE. Eq. 11 admits a UE in gNB j only if
    # (n_j + 1) * 5 < 20, i.e. at most 3 UEs; the 4th and 5th go to the weaker gNB 1.
    n = 3
    sim = [[make_full_trace(n, [1e6] * n, [-70] * n), make_full_trace(n, [1e6] * n, [-90] * n)]
           for _ in range(5)]
    results = sbgh.simulate_sbgh_users(
        5, sim, sim[0][0]["Time"].unique(), 0.1, scenario, 5000.0, 1000.0, delay=0,
        penalty_dict={"Latency": 0.02}, penalty_time=0.1)
    first = [int(r["GNodeB"].iloc[0]) for r in results]
    assert first == [0, 0, 0, 1, 1]
