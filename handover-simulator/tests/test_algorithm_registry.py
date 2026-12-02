from test_review_fixes_t2 import run_main
from handover_sim import algorithms
from handover_sim.engine import context
from handover_sim.engine import event_loop


class AlwaysStrongest:
    """Toy decider of docs/algorithms.md: hand over as soon as a neighbour is stronger than the serving gNB."""

    def decide(self, index, rsrp, serving_id):
        best = event_loop.strongest_neighbour(rsrp[:, index], serving_id)
        if best is not None and rsrp[best, index] > rsrp[serving_id, index]:
            return best
        return None

    def reset(self):
        pass


def make_always_strongest(ctx, user):
    return AlwaysStrongest()


def test_registry_has_the_five_algorithms_in_run_order():
    assert list(algorithms.REGISTRY) == ["3GPP_A3", "3GPP_REL16_CHO", "SBGH", "ideal-SBGH", "DDQN"]


def assert_complete_results(folder):
    for sub in ("ue-ideal", "gnb", "ue-restricted"):
        assert any((folder / sub).glob("*.csv")), sub
    assert (folder / "scenario.csv").exists()
    assert (folder / "scenario-score.txt").exists()


def test_a_decider_algorithm_runs_through_main(tmp_path, monkeypatch):
    monkeypatch.setitem(algorithms.REGISTRY, "toy", event_loop.event_simulation(make_always_strongest))
    run_main(tmp_path, monkeypatch, [], algorithms="toy")
    assert_complete_results(tmp_path / "out" / "results" / "toy")


def test_a_coupled_algorithm_runs_through_main(tmp_path, monkeypatch):
    def simulate_everyone_on_gnb_0(ctx):
        # a coupled algorithm owns the whole loop: here, the traces of gNB 0 as they are
        return context.run_per_ue(first_gnb_trace, ctx)

    monkeypatch.setitem(algorithms.REGISTRY, "fixed", simulate_everyone_on_gnb_0)
    run_main(tmp_path, monkeypatch, [], algorithms="fixed")
    assert_complete_results(tmp_path / "out" / "results" / "fixed")


def first_gnb_trace(user, ctx):
    return event_loop.simulate_event_ue(
        user, ctx.simDataframes[user], ctx.intervals, ctx.interval, ctx.NrMeasureInt, ctx.decision_parameter,
        ctx.penalty_time, ctx.penalty_dict, NeverHandsOver())


class NeverHandsOver:
    def decide(self, index, rsrp, serving_id):
        return None

    def reset(self):
        pass


def test_docs_example_decider_keeps_the_serving_gnb_while_it_is_the_strongest():
    import numpy as np
    rsrp = np.array([[-80.0, -90.0], [-85.0, -70.0]])  # gNB 0 strongest at interval 0, gNB 1 at interval 1
    d = AlwaysStrongest()
    assert d.decide(0, rsrp, 0) is None
    assert d.decide(1, rsrp, 0) == 1
