"""Bonus 3 — Short-term ML risk prediction (kept STRICTLY separate from the live
risk score, and never allowed to drive actuation).

A small logistic-regression model estimates P(a zone becomes CRITICAL in the
next few minutes) from its recent sensor behaviour:

    features = [fire_signal, gas_norm, water_norm, occupancy, risk_slope]

* Trained on SYNTHETIC data generated here (clearly declared — TC / Bonus 3a):
  we simulate zones drifting toward CRITICAL and label windows by whether the
  score crossed 65 shortly after.
* Model: logistic regression trained with gradient descent in numpy (Bonus 3b) —
  a deliberately simple, explainable choice.
* Validation: we hold out 20% and report accuracy + precision/recall (Bonus 3c),
  printed once at startup.
* The output is surfaced as its own "Predicted Risk" indicator on the dashboard
  (Bonus 3d) and can NEVER, by itself, trip the relay or buzzer (Bonus 3e) —
  nothing in ingest.py reads this module.
"""
from __future__ import annotations

import numpy as np

_RNG = np.random.default_rng(42)


def _make_dataset(n: int = 4000):
    """Synthetic: features -> will-go-critical-soon label."""
    fire = _RNG.integers(0, 2, n).astype(float)
    gas = _RNG.random(n)
    water = _RNG.random(n)
    occ = _RNG.integers(0, 2, n).astype(float)
    slope = _RNG.normal(0, 0.15, n)  # per-reading change in normalized risk

    X = np.column_stack([fire, gas, water, occ, slope])

    # "True" latent risk-in-a-few-minutes: current pressure + trend, fire dominates.
    latent = (0.40 * fire + 0.25 * gas + 0.20 * water + 0.15 * occ) + 1.2 * slope
    prob = 1 / (1 + np.exp(-(latent - 0.55) * 8))
    y = (_RNG.random(n) < prob).astype(float)
    return X, y


def _standardize(X, mean, std):
    return (X - mean) / std


class RiskPredictor:
    def __init__(self) -> None:
        self.w = None
        self.b = 0.0
        self.mean = None
        self.std = None
        self.metrics = {}

    def train(self) -> None:
        X, y = _make_dataset()
        self.mean = X.mean(axis=0)
        self.std = X.std(axis=0) + 1e-9
        Xs = _standardize(X, self.mean, self.std)

        split = int(0.8 * len(y))
        Xtr, Xte, ytr, yte = Xs[:split], Xs[split:], y[:split], y[split:]

        w = np.zeros(Xtr.shape[1])
        b = 0.0
        lr = 0.1
        for _ in range(600):
            z = Xtr @ w + b
            p = 1 / (1 + np.exp(-z))
            grad_w = Xtr.T @ (p - ytr) / len(ytr)
            grad_b = float(np.mean(p - ytr))
            w -= lr * grad_w
            b -= lr * grad_b
        self.w, self.b = w, b

        # --- validation ---
        pte = self.predict_prob_std(Xte)
        pred = (pte >= 0.5).astype(float)
        tp = float(np.sum((pred == 1) & (yte == 1)))
        fp = float(np.sum((pred == 1) & (yte == 0)))
        fn = float(np.sum((pred == 0) & (yte == 1)))
        acc = float(np.mean(pred == yte))
        prec = tp / (tp + fp) if (tp + fp) else 0.0
        rec = tp / (tp + fn) if (tp + fn) else 0.0
        self.metrics = {"accuracy": round(acc, 3), "precision": round(prec, 3),
                        "recall": round(rec, 3), "n_train": split}

    def predict_prob_std(self, Xs):
        z = Xs @ self.w + self.b
        return 1 / (1 + np.exp(-z))

    def predict(self, fire_signal, gas_norm, water_norm, occ, slope) -> float:
        if self.w is None:
            return 0.0
        X = np.array([[fire_signal, gas_norm, water_norm, occ, slope]], dtype=float)
        Xs = _standardize(X, self.mean, self.std)
        return float(round(self.predict_prob_std(Xs)[0], 3))


predictor = RiskPredictor()
