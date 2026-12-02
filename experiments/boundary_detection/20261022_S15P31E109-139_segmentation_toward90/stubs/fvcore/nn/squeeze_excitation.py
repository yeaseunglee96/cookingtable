"""fvcore SqueezeExcitation과 같은 파라미터 이름(block.0 / block.2)과 계산."""
import torch
import torch.nn as nn
import torch.nn.functional as F


class SqueezeExcitation(nn.Module):
    def __init__(self, num_channels, num_channels_reduced=None, reduction_ratio=2.0, is_3d=False, activation=None):
        super().__init__()
        if num_channels_reduced is None:
            num_channels_reduced = int(round(num_channels / reduction_ratio))
        if activation is None:
            activation = nn.ReLU()
        conv = nn.Conv3d if is_3d else nn.Conv2d
        self.block = nn.Sequential(conv(num_channels, num_channels_reduced, kernel_size=1, bias=True), activation,
                                   conv(num_channels_reduced, num_channels, kernel_size=1, bias=True), nn.Sigmoid())
        self.is_3d = is_3d

    def forward(self, x):
        s = F.adaptive_avg_pool3d(x, 1) if self.is_3d else F.adaptive_avg_pool2d(x, 1)
        return torch.mul(x, self.block(s))
