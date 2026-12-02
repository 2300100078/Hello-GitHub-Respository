import math

import numpy as np
import torch
import torch.nn as nn
import torch.nn.functional as F

from app.ai.simam import SimAM


class SincConv(nn.Module):
    """Mel-initialized sinc bandpass filterbank used as the RawNet2 front end."""

    @staticmethod
    def to_mel(hz):
        return 2595 * np.log10(1 + hz / 700)

    @staticmethod
    def to_hz(mel):
        return 700 * (10 ** (mel / 2595) - 1)

    def __init__(self, out_channels, kernel_size=129, sample_rate=16000, stride=16, min_low_hz=50, min_band_hz=50):
        super().__init__()
        if kernel_size % 2 == 0:
            kernel_size += 1
        self.out_channels = out_channels
        self.kernel_size = kernel_size
        self.stride = stride
        self.sample_rate = sample_rate
        self.min_low_hz = min_low_hz
        self.min_band_hz = min_band_hz

        low_hz = 30
        high_hz = sample_rate / 2 - (min_low_hz + min_band_hz)
        mel = np.linspace(self.to_mel(low_hz), self.to_mel(high_hz), out_channels + 1)
        hz = self.to_hz(mel)
        self.low_hz_ = nn.Parameter(torch.tensor(hz[:-1], dtype=torch.float32).view(-1, 1))
        self.band_hz_ = nn.Parameter(torch.tensor(np.diff(hz), dtype=torch.float32).view(-1, 1))

        half = int(kernel_size / 2)
        n_lin = torch.linspace(0, (kernel_size / 2) - 1, steps=half)
        window = 0.54 - 0.46 * torch.cos(2 * math.pi * n_lin / kernel_size)
        n = (kernel_size - 1) / 2.0
        time = 2 * math.pi * torch.arange(-n, 0) / sample_rate
        self.register_buffer("window_", window.float())
        self.register_buffer("n_", time.view(1, -1).float())

    def forward(self, waveforms):
        low = self.min_low_hz + torch.abs(self.low_hz_)
        high = torch.clamp(low + self.min_band_hz + torch.abs(self.band_hz_), self.min_low_hz, self.sample_rate / 2)
        band = (high - low)[:, 0]
        f_times_t_low = torch.matmul(low, self.n_)
        f_times_t_high = torch.matmul(high, self.n_)
        band_pass_left = ((torch.sin(f_times_t_high) - torch.sin(f_times_t_low)) / (self.n_ / 2)) * self.window_
        band_pass_center = 2 * band.view(-1, 1)
        band_pass_right = torch.flip(band_pass_left, dims=[1])
        band_pass = torch.cat([band_pass_left, band_pass_center, band_pass_right], dim=1)
        band_pass = band_pass / (2 * band[:, None])
        filters = band_pass.view(self.out_channels, 1, self.kernel_size)
        return F.conv1d(waveforms, filters, stride=self.stride)


class ResidualBlock(nn.Module):
    def __init__(self, channels):
        super().__init__()
        self.conv1 = nn.Conv1d(channels, channels, kernel_size=3, padding=1, bias=False)
        self.bn1 = nn.BatchNorm1d(channels)
        self.conv2 = nn.Conv1d(channels, channels, kernel_size=3, padding=1, bias=False)
        self.bn2 = nn.BatchNorm1d(channels)
        self.attn = SimAM()

    def forward(self, x):
        residual = x
        y = F.leaky_relu(self.bn1(self.conv1(x)), 0.2)
        y = self.bn2(self.conv2(y))
        y = self.attn(y)
        return F.leaky_relu(residual + y, 0.2)


class RawNet2(nn.Module):
    def __init__(self, channels=(32, 64, 64), embedding_dim=64, sample_rate=16000, sinc_kernel=129, sinc_stride=16):
        super().__init__()
        self.sinc = SincConv(channels[0], kernel_size=sinc_kernel, sample_rate=sample_rate, stride=sinc_stride)
        self.bn0 = nn.BatchNorm1d(channels[0])
        self.block1 = ResidualBlock(channels[0])
        self.pool1 = nn.MaxPool1d(3)
        self.proj2 = nn.Conv1d(channels[0], channels[1], kernel_size=1, bias=False)
        self.block2 = ResidualBlock(channels[1])
        self.pool2 = nn.MaxPool1d(3)
        self.proj3 = nn.Conv1d(channels[1], channels[2], kernel_size=1, bias=False)
        self.block3 = ResidualBlock(channels[2])
        self.gru = nn.GRU(channels[2], embedding_dim, batch_first=True)
        self.embed = nn.Linear(embedding_dim, embedding_dim)

    def forward(self, waveforms):
        if waveforms.dim() == 2:
            waveforms = waveforms.unsqueeze(1)
        x = F.leaky_relu(self.bn0(self.sinc(waveforms)), 0.2)
        x = self.pool1(self.block1(x))
        x = self.pool2(self.block2(self.proj2(x)))
        x = self.block3(self.proj3(x))
        x = x.transpose(1, 2)
        _output, hidden = self.gru(x)
        return self.embed(hidden[-1])
