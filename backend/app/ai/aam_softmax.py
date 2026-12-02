import torch
import torch.nn as nn
import torch.nn.functional as F


class WeightedAAMSoftmax(nn.Module):
    """Additive angular margin softmax with class weights. Margin is applied only while training."""

    def __init__(self, in_features, out_features, scale=30.0, margin=0.2):
        super().__init__()
        self.in_features = in_features
        self.out_features = out_features
        self.scale = scale
        self.margin = margin
        self.weight = nn.Parameter(torch.FloatTensor(out_features, in_features))
        nn.init.xavier_uniform_(self.weight)
        self.register_buffer("class_weight", torch.ones(out_features))

    def set_class_weights(self, weights):
        tensor = torch.tensor(weights, dtype=torch.float32)
        if tensor.numel() != self.out_features:
            raise ValueError("Class-weight length does not match the number of classes.")
        self.class_weight.copy_(tensor)

    def probabilities(self, embeddings):
        normalized = F.normalize(embeddings, dim=1, eps=1e-6)
        centers = F.normalize(self.weight, dim=1, eps=1e-6)
        cosine = F.linear(normalized, centers).clamp(-1 + 1e-6, 1 - 1e-6)
        return torch.softmax(self.scale * cosine, dim=1)

    def forward(self, embeddings, labels):
        normalized = F.normalize(embeddings, dim=1, eps=1e-6)
        centers = F.normalize(self.weight, dim=1, eps=1e-6)
        cosine = F.linear(normalized, centers).clamp(-1 + 1e-6, 1 - 1e-6)
        theta = torch.acos(cosine)
        one_hot = F.one_hot(labels, num_classes=self.out_features).float()
        target = torch.cos(theta + self.margin)
        logits = (cosine * (1.0 - one_hot)) + (target * one_hot)
        logits = logits * self.scale
        return F.cross_entropy(logits, labels, weight=self.class_weight)
