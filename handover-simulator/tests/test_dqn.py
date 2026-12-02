import numpy as np
import pytest

from handover_sim.algorithms.ddqn.agent import MLP, DQNAgent


def numerical_grads(net, x, y, eps=1e-6):
    grads = []
    for w in net.weights:
        g = np.zeros_like(w)
        it = np.nditer(w, flags=["multi_index"])
        for _ in it:
            i = it.multi_index
            old = w[i]
            w[i] = old + eps
            up = net.loss(x, y)
            w[i] = old - eps
            down = net.loss(x, y)
            w[i] = old
            g[i] = (up - down) / (2 * eps)
        grads.append(g)
    return grads


def test_mlp_backpropagation_matches_numerical_gradient():
    net = MLP([5, 4, 4, 3], learning_rate=0.01, rng=np.random.default_rng(0))
    x = np.random.default_rng(1).normal(size=(7, 5))
    y = np.random.default_rng(2).normal(scale=3.0, size=(7, 3))  # some errors beyond the Huber delta
    analytic = net.gradients(x, y)
    for a, n in zip(analytic, numerical_grads(net, x, y)):
        np.testing.assert_allclose(a, n, rtol=1e-4, atol=1e-7)


def test_first_adam_step_moves_each_weight_by_the_learning_rate():
    net = MLP([3, 4, 2], learning_rate=0.01, rng=np.random.default_rng(0))
    before = [w.copy() for w in net.weights]
    x = np.ones((2, 3))
    net.fit(x, net.predict(x) + 5.0)
    moved = np.concatenate([np.abs(w - b).ravel() for w, b in zip(net.weights, before)])
    moved = moved[moved > 0]
    np.testing.assert_allclose(moved, 0.01, rtol=1e-3)


def test_agent_uses_the_learning_rate_of_table_6():
    agent = DQNAgent(8, 17, seed=0)
    assert agent.learning_rate == 0.01
    assert agent.policy_net.learning_rate == 0.01


def test_double_dqn_target_takes_the_action_of_the_policy_net_and_the_value_of_the_target_net():
    agent = DQNAgent(2, 1, seed=0)
    agent.policy_net.predict = lambda s: np.tile([[0.0, 1.0]], (len(s), 1))  # argmax = action 1
    agent.target_net.predict = lambda s: np.tile([[10.0, 2.0]], (len(s), 1))  # max = 10 (action 0)
    targets = agent.target_q_values(np.array([0.5]), np.zeros((1, 1)), np.array([False]))
    assert targets[0] == pytest.approx(0.5 + 0.9 * 2.0)


def test_terminal_transition_target_is_the_reward():
    agent = DQNAgent(2, 1, seed=0)
    assert agent.target_q_values(np.array([0.3]), np.zeros((1, 1)), np.array([True]))[0] == pytest.approx(0.3)


def run_agent(seed):
    agent = DQNAgent(4, 3, seed=seed)
    rng = np.random.default_rng(123)
    actions = []
    for _ in range(150):
        s = rng.random(3)
        a = agent.act(s)
        actions.append(a)
        agent.remember(s, a, float(rng.random()), rng.random(3), False)
    agent.replay(100)
    return actions, [w.copy() for w in agent.policy_net.weights]


def test_agent_is_reproducible_with_a_seed():
    a1, w1 = run_agent(7)
    a2, w2 = run_agent(7)
    a3, _ = run_agent(8)
    assert a1 == a2
    for x, y in zip(w1, w2):
        np.testing.assert_array_equal(x, y)
    assert a1 != a3


def test_replay_decays_epsilon_and_syncs_target_every_sync_rate_replays():
    agent = DQNAgent(2, 1, seed=0)
    for i in range(120):
        agent.remember(np.array([i / 120]), i % 2, 1.0, np.array([i / 120]), False)
    agent.replay(100)  # first replay syncs the target net (replay_counter 0)
    for x, y in zip(agent.policy_net.weights, agent.target_net.weights):
        np.testing.assert_array_equal(x, y)
    agent.replay(100)  # second replay updates only the policy net
    assert any(not np.array_equal(x, y) for x, y in zip(agent.policy_net.weights, agent.target_net.weights))
    assert agent.epsilon == pytest.approx(0.9 * 0.995 ** 2)


def test_weights_round_trip(tmp_path):
    agent = DQNAgent(3, 2, seed=0)
    path = tmp_path / "agent.npz"
    agent.policy_net.save_weights(path)
    other = DQNAgent(3, 2, seed=1)
    other.policy_net.load_weights(path)
    for x, y in zip(agent.policy_net.weights, other.policy_net.weights):
        np.testing.assert_array_equal(x, y)
