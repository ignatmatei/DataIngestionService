"""MLflow + MinIO model registry helper.

The MLflow tracking server is configured (out-of-band) to use MinIO as the
artifact backend, so calling `mlflow.pytorch.log_model` uploads weights to
MinIO automatically. This module hides those details from callers.
"""
from __future__ import annotations

import logging
import os
from pathlib import Path
from typing import Optional

import torch

from .config import settings
from .model import PolicyValueNet

logger = logging.getLogger(__name__)

# MLflow imports are deferred so the service can still run (with registry
# uploads no-ops) when the MLflow server is unreachable in dev.
try:
    import mlflow
    import mlflow.pytorch
    MLFLOW_AVAILABLE = True
except ImportError:
    MLFLOW_AVAILABLE = False


def _configure_mlflow() -> bool:
    if not MLFLOW_AVAILABLE:
        return False
    try:
        mlflow.set_tracking_uri(settings.MLFLOW_TRACKING_URI)
        mlflow.set_experiment(settings.MLFLOW_EXPERIMENT)
        # MLflow reads MinIO creds from these env vars.
        os.environ.setdefault("MLFLOW_S3_ENDPOINT_URL", settings.MINIO_ENDPOINT)
        os.environ.setdefault("AWS_ACCESS_KEY_ID", settings.MINIO_ACCESS_KEY)
        os.environ.setdefault("AWS_SECRET_ACCESS_KEY", settings.MINIO_SECRET_KEY)
        return True
    except Exception as exc:
        logger.warning("MLflow configure failed: %s", exc)
        return False


def upload_checkpoint(
    model: PolicyValueNet,
    metrics: dict,
    params: dict,
    tag: str = "candidate",
) -> Optional[str]:
    """Log model + metrics to MLflow. Returns the run_id, or None on failure."""
    if not _configure_mlflow():
        logger.info("MLflow not available; skipping upload")
        return None
    try:
        with mlflow.start_run() as run:
            mlflow.log_params(params)
            mlflow.log_metrics(metrics)
            mlflow.set_tag("stage", tag)
            mlflow.pytorch.log_model(model, artifact_path="model")
            logger.info("Logged run %s to MLflow", run.info.run_id)
            return run.info.run_id
    except Exception as exc:
        logger.warning("MLflow upload failed: %s", exc)
        return None


def save_local_checkpoint(model: PolicyValueNet, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    torch.save(model.state_dict(), path)
    logger.info("Saved local checkpoint to %s", path)
