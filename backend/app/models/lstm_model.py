from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd
import torch
from torch import nn

from app.features.engineering import scale_stats, train_val_cut
from app.metrics import regression_metrics

SEQ_FEATURES = ["total_kwh", "outdoor_temp_c", "occupancy"]


class GRUForecaster(nn.Module):
    def __init__(self, n_features: int, hidden_size: int = 32):
        super().__init__()
        self.gru = nn.GRU(n_features, hidden_size, batch_first=True)
        self.head = nn.Sequential(nn.Linear(hidden_size, 16), nn.ReLU(), nn.Linear(16, 1))

    def forward(self, x):
        _, h = self.gru(x)
        return self.head(h[-1]).squeeze(-1)


@dataclass
class ScalerStats:
    mean: np.ndarray
    std: np.ndarray

    def transform(self, arr: np.ndarray) -> np.ndarray:
        return (arr - self.mean) / self.std

    def inverse_target(self, val, target_idx: int = 0):
        return val * self.std[target_idx] + self.mean[target_idx]


def _build_sequences(values: np.ndarray, targets: np.ndarray, lookback: int):
    xs, ys = [], []
    for i in range(lookback, len(values)):
        xs.append(values[i - lookback : i])
        ys.append(targets[i])
    return np.array(xs, dtype=np.float32), np.array(ys, dtype=np.float32)


def train_gru(df: pd.DataFrame, horizon_steps: int, lookback: int = 72, epochs: int = 10):
    data = df.sort_values("ts").reset_index(drop=True)
    raw = data[SEQ_FEATURES].to_numpy(dtype=np.float32)

    target_series = data["total_kwh"].shift(-horizon_steps).to_numpy(dtype=np.float32)
    valid_len = len(raw) - horizon_steps
    raw = raw[:valid_len]
    target_series = target_series[:valid_len]

    mean, std = scale_stats(raw)
    scaler = ScalerStats(mean=mean, std=std)
    scaled = scaler.transform(raw)
    target_scaled = (target_series - mean[0]) / std[0]

    X, y = _build_sequences(scaled, target_scaled, lookback)
    split = train_val_cut(len(X))
    X_train, y_train = X[:split], y[:split]
    X_val, y_val = X[split:], y[split:]

    torch.manual_seed(42)
    model = GRUForecaster(n_features=len(SEQ_FEATURES))
    opt = torch.optim.Adam(model.parameters(), lr=1e-3)
    loss_fn = nn.L1Loss()

    X_train_t = torch.from_numpy(X_train)
    y_train_t = torch.from_numpy(y_train)

    model.train()
    batch_size = 64
    n = len(X_train_t)
    for _ in range(epochs):
        perm = torch.randperm(n)
        for start in range(0, n, batch_size):
            idx = perm[start : start + batch_size]
            opt.zero_grad()
            pred = model(X_train_t[idx])
            loss = loss_fn(pred, y_train_t[idx])
            loss.backward()
            opt.step()

    model.eval()
    with torch.no_grad():
        if len(X_val) > 0:
            val_pred_scaled = model(torch.from_numpy(X_val)).numpy()
            val_pred = scaler.inverse_target(val_pred_scaled)
            val_true = scaler.inverse_target(y_val)
        else:
            val_pred = np.array([])
            val_true = np.array([])

    metrics = regression_metrics(val_true, val_pred, len(SEQ_FEATURES))
    residual_std = float(np.std(val_true - val_pred)) if len(val_true) else float(std[0])

    return {
        "model": model,
        "scaler": scaler,
        "lookback": lookback,
        "metrics": metrics,
        "residual_std": residual_std,
        "val_pred": val_pred,
        "val_true": val_true,
    }


def predict_latest(bundle: dict, df: pd.DataFrame) -> float:
    model: GRUForecaster = bundle["model"]
    scaler: ScalerStats = bundle["scaler"]
    lookback: int = bundle["lookback"]

    data = df.sort_values("ts").reset_index(drop=True)
    raw = data[SEQ_FEATURES].to_numpy(dtype=np.float32)[-lookback:]
    scaled = scaler.transform(raw)
    x = torch.from_numpy(scaled[None, :, :].astype(np.float32))

    model.eval()
    with torch.no_grad():
        pred_scaled = model(x).item()
    return float(scaler.inverse_target(pred_scaled))
