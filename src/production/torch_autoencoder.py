"""
Real PyTorch autoencoder for transaction anomaly detection.

This REPLACES the MLPRegressor stand-in used in src/anomaly_detection.py.
Same role in the pipeline (reconstruct "normal" transactions, use
reconstruction error as an anomaly score) - this is the actual
implementation the resume bullet refers to.

Usage (drop-in replacement inside anomaly_detection.py):

    from production.torch_autoencoder import train_autoencoder, score_autoencoder

    ae_model = train_autoencoder(X[y == 0])         # train on normal transactions only
    ae_score = score_autoencoder(ae_model, X)        # reconstruction-error score for everyone

Run this file directly for a quick self-test on random data:
    python3 src/production/torch_autoencoder.py
"""
import os
import tempfile

import numpy as np
import torch
import torch.nn as nn


class Autoencoder(nn.Module):
    def __init__(self, input_dim: int, latent_dim: int = 8):
        super().__init__()
        self.encoder = nn.Sequential(
            nn.Linear(input_dim, 32), nn.ReLU(),
            nn.Linear(32, latent_dim), nn.ReLU(),
        )
        self.decoder = nn.Sequential(
            nn.Linear(latent_dim, 32), nn.ReLU(),
            nn.Linear(32, input_dim),
        )

    def forward(self, x):
        return self.decoder(self.encoder(x))


def train_autoencoder(X_normal: np.ndarray, epochs: int = 40, lr: float = 1e-3,
                       batch_size: int = 64, device: str = "cpu") -> Autoencoder:
    """Trains the autoencoder to reconstruct normal-only transaction vectors."""
    X_tensor = torch.tensor(X_normal, dtype=torch.float32, device=device)
    model = Autoencoder(input_dim=X_normal.shape[1]).to(device)
    optimizer = torch.optim.Adam(model.parameters(), lr=lr)
    loss_fn = nn.MSELoss()

    dataset = torch.utils.data.TensorDataset(X_tensor)
    loader = torch.utils.data.DataLoader(dataset, batch_size=batch_size, shuffle=True)

    model.train()
    for epoch in range(epochs):
        total_loss = 0.0
        for (batch,) in loader:
            optimizer.zero_grad()
            reconstruction = model(batch)
            loss = loss_fn(reconstruction, batch)
            loss.backward()
            optimizer.step()
            total_loss += loss.item() * batch.size(0)
        if (epoch + 1) % 10 == 0 or epoch == 0:
            print(f"  epoch {epoch + 1:3d}/{epochs}  reconstruction MSE: {total_loss / len(dataset):.5f}")

    model.eval()
    return model


def score_autoencoder(model: Autoencoder, X: np.ndarray, device: str = "cpu") -> np.ndarray:
    """Returns a 0-1 normalised reconstruction-error anomaly score for every row of X."""
    model.eval()
    with torch.no_grad():
        X_tensor = torch.tensor(X, dtype=torch.float32, device=device)
        reconstruction = model(X_tensor).cpu().numpy()
    error = np.mean((reconstruction - X) ** 2, axis=1)
    score = (error - error.min()) / (error.max() - error.min() + 1e-12)
    return score


def save_model(model: Autoencoder, path: str):
    torch.save({"state_dict": model.state_dict(), "input_dim": model.encoder[0].in_features}, path)


def load_model(path: str, device: str = "cpu") -> Autoencoder:
    checkpoint = torch.load(path, map_location=device)
    model = Autoencoder(input_dim=checkpoint["input_dim"]).to(device)
    model.load_state_dict(checkpoint["state_dict"])
    model.eval()
    return model


if __name__ == "__main__":
    print("Self-test: training on random 'normal' data and scoring a mixed batch...")
    rng = np.random.default_rng(0)
    normal_data = rng.normal(0, 1, size=(500, 12)).astype(np.float32)
    test_data = np.vstack([
        rng.normal(0, 1, size=(50, 12)),      # normal-like
        rng.normal(6, 1, size=(10, 12)),      # clearly anomalous
    ]).astype(np.float32)

    model = train_autoencoder(normal_data, epochs=30)
    scores = score_autoencoder(model, test_data)

    print(f"\nMean anomaly score - normal-like rows:    {scores[:50].mean():.3f}")
    print(f"Mean anomaly score - anomalous rows:       {scores[50:].mean():.3f}")
    print("(the anomalous rows should score noticeably higher)")

    save_path = os.path.join(tempfile.gettempdir(), "autoencoder_selftest.pt")
    print(f"\nSaving model to {save_path} and reloading it...")
    save_model(model, save_path)
    reloaded = load_model(save_path)
    print("\nSaved and reloaded model successfully:", type(reloaded).__name__)
