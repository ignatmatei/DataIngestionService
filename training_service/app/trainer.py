"""Training loop for the policy-value network."""
from __future__ import annotations

import logging
import time
from pathlib import Path
from typing import Callable, Optional

import torch
import torch.nn.functional as F
from torch.utils.data import DataLoader

from .config import settings
from .dataset import JsonlPositionDataset, collate_batch
from .model import PolicyValueNet
from .registry import save_local_checkpoint, upload_checkpoint

logger = logging.getLogger(__name__)


def train_one_epoch(
    model: PolicyValueNet,
    loader: DataLoader,
    optimizer: torch.optim.Optimizer,
    device: torch.device,
    max_steps: Optional[int] = None,
    progress_cb: Optional[Callable[[dict], None]] = None,
) -> dict:
    model.train()
    total_policy_loss = 0.0
    total_value_loss = 0.0
    total_correct = 0
    total_samples = 0
    step = 0

    for xs, policies, values in loader:
        xs = xs.to(device)
        policies = policies.to(device)
        values = values.to(device)

        optimizer.zero_grad()
        policy_logits, value_pred = model(xs)
        policy_loss = F.cross_entropy(policy_logits, policies)
        value_loss = F.mse_loss(value_pred, values)
        loss = (settings.POLICY_LOSS_WEIGHT * policy_loss
                + settings.VALUE_LOSS_WEIGHT * value_loss)
        loss.backward()
        optimizer.step()

        with torch.no_grad():
            preds = policy_logits.argmax(dim=-1)
            total_correct += (preds == policies).sum().item()
            total_samples += policies.size(0)

        total_policy_loss += policy_loss.item() * policies.size(0)
        total_value_loss += value_loss.item() * policies.size(0)
        step += 1

        if progress_cb and step % 10 == 0:
            progress_cb({
                "step": step,
                "samples": total_samples,
                "policy_loss": total_policy_loss / max(total_samples, 1),
                "value_loss": total_value_loss / max(total_samples, 1),
                "policy_accuracy": total_correct / max(total_samples, 1),
            })

        if max_steps and step >= max_steps:
            break

    return {
        "samples": total_samples,
        "policy_loss": total_policy_loss / max(total_samples, 1),
        "value_loss": total_value_loss / max(total_samples, 1),
        "policy_accuracy": total_correct / max(total_samples, 1),
    }


def run_training_job(
    dataset_files: list[Path],
    epochs: int = 1,
    max_steps: Optional[int] = None,
    job_id: str = "manual",
    progress_cb: Optional[Callable[[dict], None]] = None,
) -> dict:
    device = torch.device(settings.DEVICE)
    model = PolicyValueNet(num_blocks=settings.NUM_RES_BLOCKS, filters=settings.NUM_FILTERS).to(device)
    optimizer = torch.optim.Adam(model.parameters(), lr=settings.LEARNING_RATE)

    dataset = JsonlPositionDataset(dataset_files)
    loader = DataLoader(
        dataset,
        batch_size=settings.BATCH_SIZE,
        collate_fn=collate_batch,
        num_workers=0,
    )

    started = time.time()
    last_metrics = {}
    for epoch in range(epochs):
        logger.info("Starting epoch %d/%d", epoch + 1, epochs)
        last_metrics = train_one_epoch(
            model, loader, optimizer, device,
            max_steps=max_steps, progress_cb=progress_cb,
        )
        logger.info("Epoch %d metrics: %s", epoch + 1, last_metrics)

    elapsed = time.time() - started
    last_metrics["elapsed_seconds"] = elapsed

    ckpt_path = settings.CHECKPOINT_DIR / f"{job_id}.pt"
    save_local_checkpoint(model, ckpt_path)

    run_id = upload_checkpoint(
        model,
        metrics=last_metrics,
        params={
            "epochs": epochs,
            "batch_size": settings.BATCH_SIZE,
            "lr": settings.LEARNING_RATE,
            "num_res_blocks": settings.NUM_RES_BLOCKS,
            "num_filters": settings.NUM_FILTERS,
            "datasets": ",".join(p.name for p in dataset_files),
        },
        tag="candidate",
    )

    return {
        "checkpoint_path": str(ckpt_path),
        "mlflow_run_id": run_id,
        **last_metrics,
    }
