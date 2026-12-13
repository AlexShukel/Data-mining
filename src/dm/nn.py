"""PyTorch part of the neural network of task 4: the dataset, the network and the training loop.

Kept apart from `models.py` so that the forecaster of task 5 does not need PyTorch installed."""
from __future__ import annotations

import torch
from torch import nn
from torch.utils.data import DataLoader, Dataset, Sampler


class FeatureRows(Dataset):
    """Rows of the feature table as tensors: one item is (inputs of a row, its target on the log scale)."""

    def __init__(self, X, y):
        self.X = torch.as_tensor(X, dtype=torch.float32)
        self.y = torch.as_tensor(y, dtype=torch.float32)

    def __len__(self) -> int:
        return len(self.X)

    def __getitem__(self, i):
        return self.X[i], self.y[i]

    def __getitems__(self, indices):
        # The DataLoader asks for a whole batch at once. The table is already in memory as two tensors,
        # so one slice is much faster than collecting the rows one by one.
        idx = torch.as_tensor(indices)
        return self.X[idx], self.y[idx]


def _batch_as_is(batch):
    return batch  # `__getitems__` already returns the batch as two tensors


class Shuffled(Sampler):
    """All rows once per epoch, in a new random order drawn from `generator`."""

    def __init__(self, n: int, generator: torch.Generator):
        self.n, self.generator = n, generator

    def __len__(self) -> int:
        return self.n

    def __iter__(self):
        return iter(torch.randperm(self.n, generator=self.generator).tolist())


def loader(data: FeatureRows, batch_size: int, shuffle_with: torch.Generator | None = None) -> DataLoader:
    """Batches of `data`: in a new random order each epoch if `shuffle_with` is given, else in table order.

    The DataLoader also draws a random number at the start of every epoch to seed worker processes. It
    gets a generator of its own for that, so the row order and the dropout depend only on the seed."""
    sampler = Shuffled(len(data), shuffle_with) if shuffle_with is not None else None
    return DataLoader(data, batch_size=batch_size, sampler=sampler, collate_fn=_batch_as_is,
                      generator=torch.Generator().manual_seed(0))


class PickupNet(nn.Module):
    """Fully connected network: hidden layers with ReLU and dropout, one output (log of 1 + vehicles)."""

    def __init__(self, n_inputs: int, hidden=(64, 32), dropout: float = 0.1):
        super().__init__()
        layers, prev = [], n_inputs
        for width in hidden:
            layers += [nn.Linear(prev, width), nn.ReLU(), nn.Dropout(dropout)]
            prev = width
        layers.append(nn.Linear(prev, 1))
        self.body = nn.Sequential(*layers)

    def forward(self, x):
        return self.body(x).squeeze(1)


@torch.no_grad()
def mean_loss(net: PickupNet, batches: DataLoader, loss_fn) -> float:
    """Mean loss per row with dropout switched off. Leaves the network in evaluation mode."""
    net.eval()
    total = sum(loss_fn(net(X), y).item() * len(y) for X, y in batches)
    return total / len(batches.dataset)


def train_network(train: FeatureRows, valid: FeatureRows | None = None, *, hidden=(64, 32), dropout=0.1,
                  lr=1e-3, weight_decay=1e-4, epochs=40, batch_size=256, loss="squared_error", seed=0):
    """Train one network. Returns (network in evaluation mode, history).

    history has one entry per epoch: the mean training loss of the epoch and, if `valid` is given, the
    loss on it after the epoch. The validation rows are only looked at; they never change the weights
    and the number of epochs is not chosen from them here (task 4 chose it by walk-forward over 2025)."""
    torch.manual_seed(seed)
    shuffle_seed = torch.Generator().manual_seed(seed)
    net = PickupNet(train.X.shape[1], hidden, dropout)
    optimizer = torch.optim.Adam(net.parameters(), lr=lr, weight_decay=weight_decay)
    loss_fn = nn.L1Loss() if loss == "absolute_error" else nn.MSELoss()
    train_batches = loader(train, batch_size, shuffle_with=shuffle_seed)
    valid_batches = loader(valid, 4096) if valid is not None else None
    history = []
    for epoch in range(1, epochs + 1):
        net.train()
        total = 0.0
        for X, y in train_batches:
            optimizer.zero_grad()
            batch_loss = loss_fn(net(X), y)
            batch_loss.backward()
            optimizer.step()
            total += batch_loss.item() * len(y)
        entry = {"epoch": epoch, "train_loss": total / len(train)}
        if valid_batches is not None:
            entry["valid_loss"] = mean_loss(net, valid_batches, loss_fn)
        history.append(entry)
    net.eval()
    return net, history


@torch.no_grad()
def predict(nets: list[PickupNet], X) -> torch.Tensor:
    """Mean output of the networks (they differ only in the seed)."""
    X = torch.as_tensor(X, dtype=torch.float32)
    return torch.stack([net(X) for net in nets]).mean(dim=0)
