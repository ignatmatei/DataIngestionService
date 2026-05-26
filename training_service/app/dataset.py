"""JSONL dataset loader producing (board_tensor, policy_index, value)."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Iterator, Tuple

import chess
import numpy as np
import torch
from torch.utils.data import IterableDataset

from .encoding import encode_board, uci_to_index


class JsonlPositionDataset(IterableDataset):
    """Streams positions from one or more JSONL files.

    Each input line: {"fen": "...", "move": "e2e4", "result": 1.0}
    Yields: (tensor[14,8,8], policy_idx, value_target in [-1, 1]).
    """

    def __init__(self, files: list[Path]):
        super().__init__()
        self.files = files

    def __iter__(self) -> Iterator[Tuple[torch.Tensor, int, float]]:
        for path in self.files:
            with open(path, "r", encoding="utf-8") as fh:
                for line in fh:
                    try:
                        rec = json.loads(line)
                        board = chess.Board(rec["fen"])
                        x = encode_board(board)
                        y_policy = uci_to_index(rec["move"])
                        # Convert {0, 0.5, 1} → {-1, 0, 1}
                        y_value = float(rec["result"]) * 2.0 - 1.0
                        yield torch.from_numpy(x), y_policy, y_value
                    except (json.JSONDecodeError, ValueError, KeyError):
                        continue


def collate_batch(batch):
    xs = torch.stack([b[0] for b in batch])
    policies = torch.tensor([b[1] for b in batch], dtype=torch.long)
    values = torch.tensor([b[2] for b in batch], dtype=torch.float32)
    return xs, policies, values
