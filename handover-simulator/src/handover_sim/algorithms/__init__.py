"""Registry of the handover algorithms: name -> simulate(ctx), which returns the ue-ideal traces (one
DataFrame per UE) of the algorithm. The CLI runs the registered algorithms in this order and writes their
results with engine.results.write_results. To add an algorithm see "Adding an algorithm" in docs/algorithms.md."""
from handover_sim.algorithms import a3, cho, sbgh


def simulate_ddqn(ctx):
    # imported at call time, so a run without DDQN does not load the DDQN modules (and tests can stub them)
    from handover_sim.algorithms.ddqn.simulate import simulate_gti_dqn_handover
    return simulate_gti_dqn_handover(
        ctx.nUEs, ctx.debug, ctx.output_folder, ctx.nGnbs, ctx.interval, ctx.simDataframes, ctx.intervals,
        ctx.scenario, ctx.packetSize, ctx.penalty_dict, ctx.penalty_time, seed=ctx.seed,
        weights_dir=ctx.ddqn_weights, run=ctx.run, episodes=ctx.ddqn_episodes,
        online_replay_every=ctx.ddqn_online_replay_every)


# the order is the run order
REGISTRY = {
    "3GPP_A3": a3.simulate,
    "3GPP_REL16_CHO": cho.simulate,
    "SBGH": sbgh.simulate_sbgh,
    "ideal-SBGH": sbgh.simulate_ideal_sbgh,
    "DDQN": simulate_ddqn,
}
