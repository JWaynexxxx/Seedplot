"""Small, reproducible synthetic experiments. No datasets or ML runtime needed."""

import math
import random
import time

# Arbitrary shapes for comparing plotting modes. These are not benchmark scores.
_METHODS = {
    "PPO": (914, 0.014, 0.0),
    "SAC": (790, 0.023, 1.1),
    "TD3": (696, 0.012, 2.5),
    "A2C": (541, 0.017, 4.2),
    "DDPG": (395, 0.014, 5.1),
    "TRPO": (300, 0.009, 3.4),
}


class DemoSource:
    def __init__(self):
        self.start = time.monotonic()

    def read(self):
        # Grow with wall time, independent of how many browsers are polling.
        end = 400 + min(600, int((time.monotonic() - self.start) / 3))
        runs = {}
        for method, (ceiling, rate, phase) in _METHODS.items():
            for seed in range(3):
                rng = random.Random(f"{method}/{seed}")
                reward, loss, success = {}, {}, {}
                drift = 0
                for i in range(end + 1):
                    x = i * 5000
                    trend = (ceiling + 80) * (1 - math.exp(-rate * i)) - 80
                    ripple = 22 * math.sin(i / 19 + phase) + 10 * math.sin(i / 6 + phase)
                    drift = 0.85 * drift + rng.gauss(0, 18)
                    value = trend + ripple + drift + (seed - 1) * 28 + rng.gauss(0, 27)
                    reward[x] = round(value, 3)
                    loss[x] = round(abs(2.5 * math.exp(-rate * i) + 0.08 + drift / 420), 5)
                    if i % 10 == 0:
                        success[x] = round(min(1, max(0, (value + 110) / 1100)), 4)
                runs[method, str(seed)] = {
                    "train/return": reward,
                    "train/loss": loss,
                    "eval/success_rate": success,
                }
        return runs, []
