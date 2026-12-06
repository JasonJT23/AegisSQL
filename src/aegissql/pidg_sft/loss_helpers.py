
from __future__ import annotations


def sequence_logps(logits, labels):

    import torch

    shifted_logits, shifted_labels = logits[:, :-1].float(), labels[:, 1:]
    valid = shifted_labels.ne(-100)
    safe = shifted_labels.masked_fill(~valid, 0)
    token_logps = torch.log_softmax(shifted_logits, dim=-1).gather(
        -1, safe.unsqueeze(-1)).squeeze(-1)
    return (token_logps * valid).sum(-1) / valid.sum(-1).clamp_min(1)


def weighted_rank_loss(chosen_logps, rejected_logps, weights, margin: float = 1.0):

    import torch.nn.functional as F

    losses = F.softplus(margin - chosen_logps + rejected_logps)
    return (losses * weights).sum() / weights.sum().clamp_min(1e-12)


def combined_loss(sft_loss, chosen_logps, rejected_logps, weights,
                  lambda_rank: float, margin: float = 1.0):
    if lambda_rank == 0 or chosen_logps is None:
        return sft_loss
    return sft_loss + lambda_rank * weighted_rank_loss(
        chosen_logps, rejected_logps, weights, margin)

