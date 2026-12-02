"""Double DQN agent of the DDQN handover solution (one agent per UE).

The networks are small multilayer perceptrons (17-32-32-8 in the paper, Table 6) implemented in
NumPy with the same building blocks as the original Keras model: Glorot-uniform weights, zero
biases, ReLU hidden layers, a linear output, the Huber loss (delta = 1) and the Adam optimizer.
NumPy keeps every run reproducible from a seed and avoids a TensorFlow dependency.

Based on: https://github.com/PacktPublishing/Advanced-Deep-Learning-with-Keras/blob/master/chapter9-drl/dqn-cartpole-9.6.1.py
"""
from collections import deque

import numpy as np

HUBER_DELTA = 1.0
ADAM_BETA1, ADAM_BETA2, ADAM_EPSILON = 0.9, 0.999, 1e-7  # Keras defaults


class MLP:
    """Fully connected network trained with the Huber loss and Adam."""

    def __init__(self, sizes, learning_rate, rng):
        self.sizes = list(sizes)
        self.learning_rate = learning_rate
        self.weights = []
        for n_in, n_out in zip(self.sizes[:-1], self.sizes[1:]):
            limit = np.sqrt(6.0 / (n_in + n_out))
            self.weights.append(rng.uniform(-limit, limit, size=(n_in, n_out)))
            self.weights.append(np.zeros(n_out))
        self.m = [np.zeros_like(w) for w in self.weights]
        self.v = [np.zeros_like(w) for w in self.weights]
        self.iterations = 0

    def _forward(self, x):
        activations = [np.atleast_2d(np.asarray(x, dtype=float))]
        n_layers = len(self.weights) // 2
        for layer in range(n_layers):
            z = activations[-1] @ self.weights[2 * layer] + self.weights[2 * layer + 1]
            activations.append(np.maximum(z, 0.0) if layer < n_layers - 1 else z)
        return activations

    def predict(self, x):
        return self._forward(x)[-1]

    def loss(self, x, y):
        error = self.predict(x) - y
        abs_error = np.abs(error)
        quadratic = np.minimum(abs_error, HUBER_DELTA)
        return float(np.mean(0.5 * quadratic ** 2 + HUBER_DELTA * (abs_error - quadratic)))

    def gradients(self, x, y):
        activations = self._forward(x)
        error = activations[-1] - y
        delta = np.clip(error, -HUBER_DELTA, HUBER_DELTA) / error.size  # d(mean Huber)/d(output)
        grads = [None] * len(self.weights)
        for layer in reversed(range(len(self.weights) // 2)):
            grads[2 * layer] = activations[layer].T @ delta
            grads[2 * layer + 1] = delta.sum(axis=0)
            if layer > 0:
                delta = (delta @ self.weights[2 * layer].T) * (activations[layer] > 0)
        return grads

    def fit(self, x, y):
        """One Adam step on the whole batch (Keras fit with batch_size = len(x), epochs = 1)."""
        grads = self.gradients(x, y)
        self.iterations += 1
        t = self.iterations
        step = self.learning_rate * np.sqrt(1 - ADAM_BETA2 ** t) / (1 - ADAM_BETA1 ** t)
        for i, g in enumerate(grads):
            self.m[i] = ADAM_BETA1 * self.m[i] + (1 - ADAM_BETA1) * g
            self.v[i] = ADAM_BETA2 * self.v[i] + (1 - ADAM_BETA2) * g * g
            self.weights[i] = self.weights[i] - step * self.m[i] / (np.sqrt(self.v[i]) + ADAM_EPSILON)

    def get_weights(self):
        return [w.copy() for w in self.weights]

    def set_weights(self, weights):
        self.weights = [np.array(w, dtype=float) for w in weights]

    def save_weights(self, path):
        np.savez(path, *self.weights)

    def load_weights(self, path):
        with np.load(path) as data:
            self.set_weights([data[f"arr_{i}"] for i in range(len(data.files))])


class DQNAgent:
    """Double DQN agent: the policy net picks the next action, the target net values it."""

    def __init__(self, nGnbs, n_states, epsilon=0.9, seed=None, learning_rate=0.01, gamma=0.9,
                 epsilon_min=0.01, epsilon_decay=0.995, memory_size=500, sync_rate=10, hidden=(32, 32)):
        self.nGnbs = nGnbs
        self.n_states = n_states
        self.gamma = gamma
        self.epsilon = epsilon
        self.epsilon_min = epsilon_min
        self.epsilon_decay = epsilon_decay
        self.memory_size = memory_size
        self.memory = deque(maxlen=memory_size)
        self.sync_rate = sync_rate
        self.learning_rate = learning_rate
        self.replay_counter = 0
        self.rng = np.random.default_rng(seed)
        sizes = [n_states, *hidden, nGnbs]
        self.policy_net = MLP(sizes, learning_rate, self.rng)
        self.target_net = MLP(sizes, learning_rate, self.rng)

    def remember(self, state, action, reward, next_state, done):
        self.memory.append((np.asarray(state, dtype=float), int(action), float(reward),
                            np.asarray(next_state, dtype=float), bool(done)))

    def act(self, state):
        if self.rng.random() <= self.epsilon:
            return int(self.rng.integers(0, self.nGnbs))
        return int(np.argmax(self.policy_net.predict(state)[0]))

    def target_q_values(self, rewards, next_states, dones):
        next_actions = np.argmax(self.policy_net.predict(next_states), axis=1)
        next_values = self.target_net.predict(next_states)[np.arange(len(next_actions)), next_actions]
        return np.where(dones, rewards, rewards + self.gamma * next_values)

    def replay(self, batch_size):
        """One training step on a random minibatch, then epsilon decay and target sync."""
        idx = self.rng.choice(len(self.memory), size=batch_size, replace=False)
        batch = [self.memory[i] for i in idx]
        states = np.array([b[0] for b in batch])
        actions = np.array([b[1] for b in batch])
        rewards = np.array([b[2] for b in batch])
        next_states = np.array([b[3] for b in batch])
        dones = np.array([b[4] for b in batch])

        q_values = self.policy_net.predict(states)
        q_values[np.arange(batch_size), actions] = self.target_q_values(rewards, next_states, dones)
        self.policy_net.fit(states, q_values)

        if self.epsilon > self.epsilon_min:
            self.epsilon *= self.epsilon_decay
        if self.replay_counter % self.sync_rate == 0:
            self.update_target_weights()
        self.replay_counter += 1

    def update_target_weights(self):
        self.target_net.set_weights(self.policy_net.get_weights())

    def save(self, prefix):
        self.policy_net.save_weights(f"{prefix}_policy.npz")
        self.target_net.save_weights(f"{prefix}_target.npz")

    def load(self, prefix):
        self.policy_net.load_weights(f"{prefix}_policy.npz")
        self.target_net.load_weights(f"{prefix}_target.npz")
