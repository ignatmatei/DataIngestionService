"""Loads the PyTorch model from local disk (or initialises a fresh one).

In production the file at MODEL_CHECKPOINT_PATH is mounted from a shared
volume / object-store sync sidecar; the loader re-reads it periodically so
that a freshly trained checkpoint becomes active without restarting the pod.
"""
from __future__ import annotations

import logging
import os
import threading
from pathlib import Path
from typing import Optional

import torch

from .config import settings
from .model import PolicyValueNet

logger = logging.getLogger(__name__)


class ModelHolder:
    def __init__(self) -> None:
        self._device = torch.device(settings.DEVICE)
        self._lock = threading.Lock()
        self._model: PolicyValueNet = self._fresh_model()
        self._mtime: float = 0.0

    def _fresh_model(self) -> PolicyValueNet:
        m = PolicyValueNet(num_blocks=settings.NUM_RES_BLOCKS,
                           filters=settings.NUM_FILTERS).to(self._device)
        m.eval()
        return m

    @property
    def device(self) -> torch.device:
        return self._device

    def get(self) -> PolicyValueNet:
        return self._model

    def maybe_reload(self) -> bool:
        path = Path(settings.MODEL_CHECKPOINT_PATH)
        if not path.exists():
            return False
        mtime = path.stat().st_mtime
        if mtime <= self._mtime:
            return False
        try:
            state = torch.load(path, map_location=self._device)
            with self._lock:
                new_model = self._fresh_model()
                new_model.load_state_dict(state)
                new_model.eval()
                self._model = new_model
                self._mtime = mtime
            logger.info("Loaded model checkpoint from %s", path)
            return True
        except Exception as exc:
            logger.warning("Failed to load checkpoint %s: %s", path, exc)
            return False


model_holder = ModelHolder()
