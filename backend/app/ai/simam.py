import torch
import torch.nn as nn


class SimAM(nn.Module):
    """Parameter-free SimAM attention over the last dimension of a 1D feature map."""

    def __init__(self, lambd=1e-4):
        super().__init__()
        self.lambd = lambd

    def forward(self, x):
        # x: (batch, channels, time)
        neuron_count = x.shape[-1] - 1
        if neuron_count < 1:
            return x
        mean = x.mean(dim=-1, keepdim=True)
        squared_diff = (x - mean) ** 2
        variance = squared_diff.sum(dim=-1, keepdim=True) / neuron_count
        energy = squared_diff / (4 * (variance + self.lambd)) + 0.5
        return x * torch.sigmoid(energy)
