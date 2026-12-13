"""Anomaly detection with two independent checks: a rolling control chart on total load,
and an autoencoder over the five consumption channels. A reading both flag is high severity."""

from __future__ import annotations

import numpy as np
import pandas as pd
import torch
from torch import nn

from app.config import AUTOENCODER_PERCENTILE, CONTROL_CHART_WINDOW, CONTROL_CHART_Z
from app.features.engineering import scale_stats

AE_FEATURES = ["total_kwh", "hvac_kwh", "lighting_kwh", "plug_kwh", "elevator_kwh"]
CONTROL_CHART_MIN_HOURS = 24
# A control-chart flag alone counts as high severity this far past the limit.
HIGH_Z_FACTOR = 1.5
# Train only on readings the control chart thinks are normal, if there are enough of them.
MIN_NORMAL_ROWS = 20


class Autoencoder(nn.Module):
    def __init__(self, n_features: int, latent: int = 3):
        super().__init__()
        self.encoder = nn.Sequential(nn.Linear(n_features, 8), nn.ReLU(), nn.Linear(8, latent))
        self.decoder = nn.Sequential(nn.Linear(latent, 8), nn.ReLU(), nn.Linear(8, n_features))

    def forward(self, x):
        return self.decoder(self.encoder(x))


def control_chart_flags(series: pd.Series) -> pd.DataFrame:
    rolling = series.rolling(CONTROL_CHART_WINDOW, min_periods=CONTROL_CHART_MIN_HOURS)
    rolling_mean = rolling.mean()
    rolling_std = rolling.std().replace(0, np.nan)
    z = (series - rolling_mean) / rolling_std
    flagged = z.abs() >= CONTROL_CHART_Z
    return pd.DataFrame({"expected": rolling_mean, "z_score": z, "flagged": flagged.fillna(False)})


def train_autoencoder(df: pd.DataFrame, control_flags: pd.Series, epochs: int = 30) -> dict:
    """Train on normal-looking rows, then score every row by reconstruction error."""
    data = df[AE_FEATURES].to_numpy(dtype=np.float32)
    normal_mask = ~control_flags.fillna(False).to_numpy()
    normal_data = data[normal_mask] if normal_mask.sum() > MIN_NORMAL_ROWS else data

    mean, std = scale_stats(normal_data)
    x = torch.from_numpy(((normal_data - mean) / std).astype(np.float32))

    torch.manual_seed(42)
    model = Autoencoder(n_features=len(AE_FEATURES))
    optimiser = torch.optim.Adam(model.parameters(), lr=1e-3)
    loss_fn = nn.MSELoss()
    model.train()
    for _ in range(epochs):
        optimiser.zero_grad()
        loss = loss_fn(model(x), x)
        loss.backward()
        optimiser.step()

    model.eval()
    all_scaled = ((data - mean) / std).astype(np.float32)
    with torch.no_grad():
        reconstructed = model(torch.from_numpy(all_scaled)).numpy()
    errors = np.mean((all_scaled - reconstructed) ** 2, axis=1)

    return {
        "model": model,
        "mean": mean,
        "std": std,
        "threshold": float(np.percentile(errors, AUTOENCODER_PERCENTILE)),
        "errors": errors,
    }


def _method(control_chart: bool, autoencoder: bool) -> str | None:
    if control_chart and autoencoder:
        return "both"
    if control_chart:
        return "control_chart"
    if autoencoder:
        return "autoencoder"
    return None


def _severity(method: str | None, z_score: float) -> str:
    if method == "both":
        return "high"
    if method == "control_chart" and abs(z_score) >= CONTROL_CHART_Z * HIGH_Z_FACTOR:
        return "high"
    return "medium" if method else "low"


def detect(df: pd.DataFrame) -> pd.DataFrame:
    """One row per reading, with each check's result, the method that flagged it and a severity."""
    data = df.sort_values("ts").reset_index(drop=True)
    chart = control_chart_flags(data["total_kwh"])
    autoencoder = train_autoencoder(data, chart["flagged"])

    result = data[["ts", "floor", "total_kwh"]].copy()
    result["expected"] = chart["expected"]
    result["control_chart_flag"] = chart["flagged"]
    result["control_chart_z"] = chart["z_score"]
    result["autoencoder_score"] = autoencoder["errors"]
    result["autoencoder_flag"] = autoencoder["errors"] >= autoencoder["threshold"]

    result["method"] = [
        _method(cc, ae) for cc, ae in zip(result["control_chart_flag"], result["autoencoder_flag"], strict=True)
    ]
    result["is_anomaly"] = result["method"].notna()
    result["severity"] = [_severity(m, z) for m, z in zip(result["method"], result["control_chart_z"], strict=True)]
    return result
