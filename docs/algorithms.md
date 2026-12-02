# Handover Algorithms

This document describes the handover algorithms implemented in the simulator. All algorithms share the same
input (ns-3 traces loaded as `simDataframes[ue][gnb]`) and only choose the serving gNB of every UE in every
interval; the CLI then writes the same result files for all of them ([outputs](outputs.md)). Module paths are
relative to the package `handover-simulator/src/handover_sim/`.

---

## 1. 3GPP Rel.15 A3 Event-Triggered Handover

**Module:** `algorithms/a3.py`  
**Results folder:** `results/3GPP_A3/`

### Description

Implements the standard handover procedure defined in 3GPP TS 36.331 / TS 38.331, based on the **A3 measurement event**: a handover is prepared when a neighbouring cell's signal becomes stronger than the serving cell by more than a configurable margin, and that condition holds for the Time-To-Trigger (TTT) duration.

### Decision rule

An A3 event fires when:

$$
\text{RSRP}_\text{neighbour} - \text{RSRP}_\text{serving} > \text{Hys} + \text{A3Offset}
$$

(TS 38.331 5.5.4.4, Inequality A3-1, strict, with the cell and object offsets at 0.) As in TS 38.331
5.5.4.1, the entering condition must be fulfilled for all measurements taken during the TTT, and every
neighbour has its own TTT timer: a measurement where a neighbour does not fulfil it (including the
hysteresis zone between the entering and the leaving condition) restarts that neighbour's timer. The
condition is checked every `NrMeasureInt` with the RSRP of that interval; if it holds from measurement
k0 until k0 + TTT/`NrMeasureInt`, the handover is decided there and the target serves the UE from the
next interval (condition true from interval 3 with TTT = 100 ms: served by the target from interval 5).
If several neighbours complete their TTT together, the target is the strongest. CHO uses the same
timing in each of its two stages. The RSRP is the value of the trace (no layer 3 filtering).

Common to every algorithm: in interval 0 each UE attaches to the gNB with the strongest RSRP (A3, CHO and
DDQN; SBGH attaches to its best scored candidate), and a decision taken with the data of interval k takes
effect at k+1. The only exception is the ideal SBGH (t_delay = 0), which decides and acts in the same
interval. A UE with no finite RSRP in interval 0 (ns-3 writes -inf until the first packet arrives) is not
connected; A3 and CHO attach it in the first interval where some gNB has a finite RSRP, and DDQN when its
agent is admitted. The first attachment is not a handover and has no penalty.

### Key parameters

| Parameter | CLI flag | Default | Description |
|-----------|----------|---------|-------------|
| Hysteresis | `--Hys` | `5.0 dB` | Prevents ping-pong handovers |
| A3 Offset | `--A3Offset` | `3.0 dB` | Additional offset applied to the event condition |
| Time-To-Trigger | `--ttt` | `0.1 s` | Duration the condition must hold before triggering |
| Measurement interval | `--NrMeasureInt` | `0.1 s` | How often the RSRP is evaluated |
| Handover penalty time | `--HOInterval` | `0.1 s` | Duration of the handover penalty; no new handover is evaluated until it ends |

### Handover penalty

After each handover, a short service interruption is modelled by degrading the `Latency` column of the new serving cell by `penalty_dict["Latency"]` (default 20 ms) for one `penalty_time` period (`--HOInterval`). It applies to every algorithm (A3, CHO, SBGH, DDQN).

### Latency and jitter of the traces

ns-3 writes `LatencySum` and `JitterSum` as running means since t = 0 (FlowMonitor `delaySum / rxPackets`).
`inputs.load_dataframes` turns them into the mean of each interval, `diff(X * RxPackets) / diff(RxPackets)`
(0 when no packet arrives), so every algorithm and metric works with per-interval latency.

---

## 2. 3GPP Rel.16 Conditional Handover (CHO)

**Module:** `algorithms/cho.py`  
**Results folder:** `results/3GPP_REL16_CHO/`

### Description

Implements the **Conditional Handover** mechanism introduced in 3GPP Release 16. In CHO, the UE prepares a set of candidate cells in advance (handover command is buffered), and the actual handover execution is triggered only when a radio condition is satisfied, which decouples preparation from execution.

This reduces handover interruption time because the UE does not need to wait for an explicit command from the source base station when conditions deteriorate rapidly (e.g., at cell edge).

### Differences from Rel.15 A3

| Aspect | 3GPP Rel.15 | 3GPP Rel.16 CHO |
|--------|------------|-----------------|
| Preparation | On trigger | Proactive (ahead of time) |
| Execution | Immediately after trigger | When execution condition is met |
| Robustness to sudden signal drops | Lower | Higher |

### Parameters

CHO has two stages (TS 38.331 5.3.5.13 and Sec. IV-A of the paper):

1. **Preparation.** The source gNB configures the A3 event with the Rel.15 parameters (`A3Offset`, `Hys`, `TTT`), evaluated per neighbour exactly as in A3. When it triggers for a neighbour, the network prepares that cell as a candidate: at most 8 candidates (`maxNrofCondCells-r16`), the strongest first. The conditional reconfiguration reaches the UE after the measurement report, so the UE evaluates a new candidate from the next measurement; no other preparation latency is modelled.
2. **Execution.** For each candidate the UE evaluates condEventA3 (5.3.5.13.4) with the parameters of the candidate band: FR1 candidates use `A3Offset`, `Hys` and `TTT`; FR2 candidates use `A3Offset`, `Hys_FR2` (default 6 dB) and `TTT_FR2` (default 2 x TTT = 200 ms), as in Table 6 of the paper. The condition must hold for all measurements during the TTT; a measurement that does not fulfil it restarts that candidate's timer. The leaving condition does not remove a candidate (only the network removes candidates; here they stay until the handover). The UE executes towards the first candidate that completes its TTT (the strongest if several complete it together, a UE implementation choice), and the handover releases every candidate.

A cell that is not a candidate can never be the target, and a candidate needs the preparation TTT plus its execution TTT: with TTT = 100 ms and the condition true from interval 3, the UE is served by the target from interval 5 with A3 and from interval 7 with CHO. The simulator does not model the handover command delay or handover failures, which are what CHO is meant to reduce, so it cannot show that benefit.

---

## 3. Score-Based Greedy Handover (SBGH)

**Module:** `algorithms/sbgh.py`  
**Results folder:** `results/SBGH/` and `results/ideal-SBGH/`

### Description

Every gNB gets a score from its trace row (`network/scoring.py`) and the UE goes to the best candidate.

$$
\text{score} = \alpha \cdot \frac{\text{BW}_\text{user}}{\text{BW}_\text{max}} \cdot p(\text{RSRP}), \qquad p = \begin{cases} 1 & \text{RSRP} > -80 \text{ dBm} \\ \frac{\text{RSRP} + 100}{20} & \text{otherwise} \end{cases}
$$

- $\text{BW}_\text{user}$: `User_Bandwidth_Hz` of the band of the gNB ([scenario file](scenario-format.md)),
  $\text{BW}_\text{max}$ = 2 GHz.
- $p$ is not clamped below: an RSRP of -100 dBm or less gives a score of 0 or less.
- $\alpha$ (`--alpha`) multiplies every score, so it does not change any decision; `--beta` is passed to
  the score function but not used.

### Decision

- **Candidates:** gNBs with a positive score that can take one more UE, $(n_j + 1) \cdot R_\text{user} <
  R_\text{gNB}$ (Eq. 11 of the paper), where $n_j$ counts the other UEs of gNB j and $R$ is 4 bit/s/Hz times
  the user or gNB bandwidth of the band.
- **When:** a connected UE is evaluated every `HANDOVER_INTERVAL` = 100 intervals (10 s with `--int 0.1`);
  a UE that is not connected is evaluated at every interval.
- **Handover:** to the best candidate only if its score is more than `SCORE_THRESHOLD` = 1.25 times the score
  of the serving gNB. A UE that is not connected attaches to the best candidate directly.
- UEs are evaluated one after the other in each interval, so the admission of a UE sees the UEs placed before it.

### Variants

| Variant | Data used for the decision | Folder |
|---------|----------------------------|--------|
| `SBGH` | trace of the previous interval (`DELAY_INTERVALS` = 1) | `results/SBGH/` |
| `ideal-SBGH` | trace of the same interval (no delay) | `results/ideal-SBGH/` |

The ideal variant is an upper bound for the delayed one.

---

## 4. Multi-Agent Double Deep Q-Network (MA-DDQN)

**Module:** `algorithms/ddqn/simulate.py`  
**Agent:** `algorithms/ddqn/agent.py`: `DQNAgent` class  
**Environment:** `algorithms/ddqn/environment.py`: `Environment` class  
**Results folder:** `results/DDQN/`

### Description

A reinforcement learning approach where each UE is controlled by an independent `DQNAgent`. The agent learns a policy mapping radio observations to gNB selection decisions, optimising long-term cumulative throughput while minimising handover cost.

It uses a **Double DQN** architecture (separate policy and target networks) to reduce overestimation of Q-values.

### State space

At each decision step the agent observes 2g + 1 values (g = number of gNBs):

- the RSRP of every gNB, quantized as in Table 9 of the paper (> -60 dBm: 0, (-80, -60]: 0.25,
  (-100, -80]: 0.5, (-120, -100]: 0.75, <= -120 dBm: 1),
- the ID of the serving gNB (-1 when not connected),
- the occupation of every gNB, quantized as in Table 10 (0: 0, (0, 0.5]: 0.25, (0.5, 0.75]: 0.5,
  (0.75, 1): 0.75, >= 1: 1).

### Action space

Discrete: select one of the $N_\text{gNB}$ available gNodeBs.

### Reward

Throughput of the UE in the next interval divided by 385 Mbit/s; -1 if the request could not be admitted, the UE is not connected or the gNB is saturated.

### Neural network

```
Input (2g + 1) -> Dense(32, ReLU) -> Dense(32, ReLU) -> Dense(g, linear)
Loss: Huber loss (delta = 1.0)
Optimizer: Adam (learning rate 0.01)
```

The networks are implemented in NumPy (`algorithms/ddqn/agent.py`, Glorot-uniform weights as in Keras) and every
agent draws from its own generator seeded with `--seed`, so a run is reproducible.

### Training hyperparameters

| Hyperparameter | Value |
|----------------|-------|
| Discount factor γ | 0.9 |
| Replay memory size | 500 |
| Batch size | 100 |
| Initial ε (exploration) | 0.9 |
| Min ε | 0.01 |
| ε decay | 0.995 per replay (one replay every 100 intervals, i.e. one per training episode) |
| Target network sync rate | every 10 replays (10 training episodes) |
| Training episodes | 900, of 100 intervals each (the first interval of every 100 of the trace) |
| Learning rate | 0.01 |

### Training loop

1. At each time step the agent observes the environment state.
2. With probability ε it chooses a random gNB (exploration); otherwise it picks $\arg\max_a Q(s, a; \theta)$ (exploitation).
3. The experience $(s, a, r, s', \text{done})$ is stored in the replay buffer.
4. After accumulating sufficient experience, a minibatch is sampled and the policy network is updated using the DDQN target:

$$
y = r + \gamma \cdot Q(s', \arg\max_{a'} Q(s', a'; \theta); \theta^-)
$$

5. Every `sync_rate` replays the target network weights $\theta^-$ are copied from the policy network.

### Phases

1. **Offline training** (`train_ddqn_agents`, `python -m handover_sim --ddqn-train-only DIR`): 900 episodes on the
   100-fold reduced trace; saves `agent_<i>_{policy,target}.npz` and `rewards.csv` (mean reward per
   episode).
2. **Evaluation with online learning** (`python -m handover_sim --ddqn-weights DIR`): UE i starts from trained agent
   i mod n with epsilon = 0.01 and keeps learning (one replay every 100 intervals) during one pass over
   the full trace. `--ddqn-online-replay-every N` changes that period (0 freezes the pre-trained
   agents), for ablations of the online learning; the paper value is 100. Without `--ddqn-weights`, the
   agents are first trained on the given trace and saved in `results/DDQN/train_results/`.

---

## Adding an algorithm

The CLI builds one `SimulationContext` (`engine/context.py`: traces, scenario, penalty, CLI parameters)
and runs every algorithm of the registry `algorithms/__init__.py` in its order. An algorithm is a function
`simulate(ctx)` that returns the `ue-ideal` traces (one DataFrame per UE); the framework then calls
`write_results`, which writes `ue-ideal`, `gnb`, `ue-restricted`, `scenario.csv` and `scenario-score.txt`
for every algorithm in the same way. The algorithm only decides which gNB serves each UE.

**Measurement based, one UE at a time** (A3, CHO): write a decider and reuse the common event loop
(`simulate_event_ue`: initial attachment, handover penalty, metrics, measurement timer). `decide` is
called at each measurement when no handover is in progress and returns the target gNB or `None`;
`reset` is called after a handover. The factory must be a module level function (it is sent to the
process pool).

```python
# src/handover_sim/algorithms/strongest.py
from handover_sim.engine import event_loop


class StrongestDecider:
    """Hand over as soon as a neighbour is stronger than the serving gNB (no hysteresis, TTT = 0)."""

    def decide(self, index, rsrp, serving_id):  # rsrp[gnb, interval]
        best = event_loop.strongest_neighbour(rsrp[:, index], serving_id)
        if best is not None and rsrp[best, index] > rsrp[serving_id, index]:
            return best
        return None

    def reset(self):
        pass


def make_decider(ctx, user):
    return StrongestDecider()


simulate = event_loop.event_simulation(make_decider)
```

**Coupled UEs** (SBGH, DDQN): write `simulate(ctx)` with its own loop over the UEs and return the
traces. Build each record with `engine.event_loop.interval_metrics` so that the columns are the common
ones.

Then add one line to `REGISTRY` in `algorithms/__init__.py` (`"strongest": strongest.simulate`);
the name is the `--algorithms` value and the results folder. `tests/test_algorithm_registry.py` shows
a toy algorithm run through the CLI.
