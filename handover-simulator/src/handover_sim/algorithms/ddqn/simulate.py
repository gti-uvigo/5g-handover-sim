"""DDQN handover: offline training of one agent per UE and online evaluation."""
import glob
import logging
import os

import numpy as np
import pandas as pd

from handover_sim.algorithms.ddqn.agent import DQNAgent
from handover_sim.algorithms.ddqn.environment import Environment


def weighted_avg(df, value_column, weight_column):
    weighted_sum = (df[value_column] * df[weight_column]).sum()
    weight_sum = df[weight_column].sum()
    if weight_sum == 0:
        return float("nan")
    return weighted_sum / weight_sum

ALGORITHM = "DDQN"

# Offline training of the paper (Sec. V-A, Table 6): 900 episodes on a 100-fold reduced trace
# (the first interval of every group of 100), batch of 100 entries.
TRAIN_EPISODES = 900
TRAIN_STRIDE = 100
BATCH_SIZE = 100
REPLAY_EVERY = 100  # intervals between two replays (online learning keeps doing it)
EVAL_EPSILON = 0.01  # exploration of the pre-trained agents (epsilon_min)


def agent_seed(seed, ue_id, phase, run=1):
    """Independent, reproducible random stream per agent, phase (0 = training, 1 = evaluation) and
    repetition RUN. Run 1 keeps the stream used before repetitions existed."""
    return [seed, phase, ue_id] if run == 1 else [seed, phase, ue_id, run]


def run_episode(env, agents, nUEs, learn=True, record=False, replay_every=REPLAY_EVERY):
    """One pass over the environment intervals, with one replay every replay_every intervals when learning.
    Returns the mean reward of every UE."""
    env.reset()
    if record:
        env.start_trace_recording()
        env.get_internal_actions()  # row of interval 0: the initial attachment
    episode_rewards = [[] for _ in range(nUEs)]
    while not env.is_done():
        i, _ = env.get_current_interval()
        observations = [env.get_observation(ue_id) for ue_id in range(nUEs)]
        actions = [agents[ue_id].act(observations[ue_id]) for ue_id in range(nUEs)]
        for ue_id, action in enumerate(actions):
            env.set_action(ue_id, action)
        env.step()
        done = env.is_done()
        for ue_id in range(nUEs):
            reward = env.get_reward(ue_id)
            episode_rewards[ue_id].append(reward)
            if learn:
                # as in the original code, only the last transition of the recorded (evaluation)
                # episode is stored as terminal; training episodes are truncated, not terminal
                agents[ue_id].remember(observations[ue_id], actions[ue_id], reward,
                                       env.get_observation(ue_id), done and record)
                if i % replay_every == 0 and len(agents[ue_id].memory) > BATCH_SIZE:
                    agents[ue_id].replay(BATCH_SIZE)
    if record:
        env.stop_trace_recording()
    return [float(np.mean(r)) for r in episode_rewards]


def train_ddqn_agents(nUEs, nGnbs, interval, simDataframes, intervals, scenario, packetSize, penalty_dict,
                      penalty_time, seed, out_dir, episodes=None, stride=None, run=1):
    """Offline training of one agent per UE on the reduced trace; saves agent_<ue>_{policy,target}.npz
    and rewards.csv (mean reward of every episode, Fig. 6 of the paper) in out_dir."""
    episodes = TRAIN_EPISODES if episodes is None else episodes
    stride = TRAIN_STRIDE if stride is None else stride
    reduced = [[df.iloc[::stride].reset_index(drop=True) for df in ue] for ue in simDataframes]
    env = Environment(reduced, list(intervals[::stride]), scenario, nUEs, interval, packetSize,
                      penalty_dict=penalty_dict, penalty_time=penalty_time)
    n_states = env.get_observation(0).shape[0]
    agents = [DQNAgent(nGnbs, n_states, seed=agent_seed(seed, ue_id, 0, run)) for ue_id in range(nUEs)]
    os.makedirs(out_dir, exist_ok=True)
    rewards = []
    for e in range(episodes):
        rewards.append(float(np.mean(run_episode(env, agents, nUEs))))
        logging.info(f"DDQN training episode {e} - mean reward {rewards[-1]:.4f} - epsilon {agents[0].epsilon:.4f}")
    for ue_id, agent in enumerate(agents):
        agent.save(os.path.join(out_dir, f"agent_{ue_id}"))
    pd.DataFrame({"episode": range(episodes), "mean_reward": rewards}).to_csv(
        os.path.join(out_dir, "rewards.csv"), index=False)
    return agents


def load_ddqn_agents(nUEs, nGnbs, n_states, weights_dir, seed, run=1):
    """Pre-trained agents for nUEs UEs: UE i gets a copy of trained agent i mod n (the paper clones the
    trained agents for the UEs added to the network)."""
    n_trained = len(glob.glob(os.path.join(weights_dir, "agent_*_policy.npz")))
    if n_trained == 0:
        raise FileNotFoundError(f"no agent_*_policy.npz in {weights_dir}")
    agents = []
    for ue_id in range(nUEs):
        agent = DQNAgent(nGnbs, n_states, epsilon=EVAL_EPSILON, seed=agent_seed(seed, ue_id, 1, run))
        agent.load(os.path.join(weights_dir, f"agent_{ue_id % n_trained}"))
        agents.append(agent)
    return agents


def simulate_gti_dqn_handover(nUEs=False,debug=False,traces_sim_folder=str, nGnbs=int, interval=float ,simDataframes=None ,intervals=None ,scenario=None, packetSize=int, penalty_dict=None, penalty_time=0.1, seed=1234, weights_dir=None, run=1, episodes=None, online_replay_every=REPLAY_EVERY):
    """DDQN handover. With weights_dir, the agents are loaded from it (see load_ddqn_agents); otherwise
    they are first trained offline on this trace and saved in results/DDQN/train_results. Then one
    episode over the whole trace is run with online learning (one replay every online_replay_every
    intervals; 0 freezes the agents). Returns the traces of the UEs of that episode."""
    result_folder_path = os.path.join(traces_sim_folder, "results", ALGORITHM)
    os.makedirs(result_folder_path, exist_ok=True)

    env = Environment(simDataframes, intervals, scenario, nUEs, interval, packetSize, penalty_dict=penalty_dict, penalty_time=penalty_time)
    n_states = env.get_observation(0).shape[0]
    if weights_dir is None:
        weights_dir = os.path.join(result_folder_path, "train_results")
        train_ddqn_agents(nUEs, nGnbs, interval, simDataframes, intervals, scenario, packetSize,
                          penalty_dict, penalty_time, seed, weights_dir, episodes=episodes, run=run)
    agents = load_ddqn_agents(nUEs, nGnbs, n_states, weights_dir, seed, run)

    run_episode(env, agents, nUEs, learn=online_replay_every > 0, record=True,
                replay_every=online_replay_every or REPLAY_EVERY)
    return env.get_traces()
