"""PUCT-style Monte Carlo Tree Search using the policy-value network.

Pure-Python; intended for hundreds-to-thousands of simulations per move on CPU.
The network is evaluated on each newly expanded leaf to produce priors and a
value estimate. Visit counts on the root determine the chosen move.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Dict, Optional

import chess
import numpy as np
import torch
import torch.nn.functional as F

from .config import settings
from .encoding import encode_board, move_to_index
from .model import PolicyValueNet


@dataclass
class Node:
    prior: float = 0.0
    visits: int = 0
    value_sum: float = 0.0
    children: Dict[chess.Move, "Node"] = field(default_factory=dict)

    def expanded(self) -> bool:
        return bool(self.children)

    def avg_value(self) -> float:
        return self.value_sum / self.visits if self.visits else 0.0


class MCTS:
    """Stateless MCTS searcher; one instance per server, called per move."""

    def __init__(self, model: PolicyValueNet, device: torch.device):
        self.model = model
        self.device = device

    @torch.no_grad()
    def _evaluate(self, board: chess.Board) -> tuple[dict, float]:
        x = encode_board(board)
        tensor = torch.from_numpy(x).unsqueeze(0).to(self.device)
        policy_logits, value = self.model(tensor)
        probs = F.softmax(policy_logits[0], dim=-1).cpu().numpy()
        v = float(value.item())

        # Mask priors to legal moves only and renormalise.
        legal = list(board.legal_moves)
        priors: Dict[chess.Move, float] = {}
        total = 0.0
        for mv in legal:
            p = float(probs[move_to_index(mv)])
            priors[mv] = p
            total += p
        if total <= 0:
            uniform = 1.0 / max(len(legal), 1)
            priors = {m: uniform for m in legal}
        else:
            priors = {m: p / total for m, p in priors.items()}
        return priors, v

    def _select(self, node: Node, c_puct: float) -> chess.Move:
        total_visits = sum(child.visits for child in node.children.values())
        best_score = -float("inf")
        best_move = None
        for move, child in node.children.items():
            q = -child.avg_value()  # opponent's POV becomes ours
            u = c_puct * child.prior * math.sqrt(total_visits + 1) / (1 + child.visits)
            score = q + u
            if score > best_score:
                best_score = score
                best_move = move
        return best_move

    def search(
        self,
        board: chess.Board,
        simulations: int,
        c_puct: Optional[float] = None,
    ) -> tuple[chess.Move, dict]:
        """Run `simulations` rollouts, return (best_move, analysis_dict)."""
        if board.is_game_over():
            raise ValueError("Cannot search on a terminal position")

        c_puct = c_puct if c_puct is not None else settings.C_PUCT

        root = Node()
        priors, _ = self._evaluate(board)
        for move, prior in priors.items():
            root.children[move] = Node(prior=prior)

        for _ in range(simulations):
            node = root
            sim_board = board.copy(stack=False)
            path = [node]

            # Selection: descend until we hit a leaf
            while node.expanded() and not sim_board.is_game_over():
                move = self._select(node, c_puct)
                if move is None:
                    break
                sim_board.push(move)
                node = node.children[move]
                path.append(node)

            # Evaluation
            if sim_board.is_game_over():
                outcome = sim_board.outcome()
                if outcome is None or outcome.winner is None:
                    value = 0.0
                else:
                    # outcome.winner is the colour that won the game on the
                    # board *now*; sim_board.turn is the player about to move
                    # at the terminal position (who has lost).
                    value = -1.0
            else:
                priors, value = self._evaluate(sim_board)
                for move, prior in priors.items():
                    node.children[move] = Node(prior=prior)

            # Backup. Value is from the perspective of the side to move at the
            # leaf; flip sign on each step back up the tree.
            for n in reversed(path):
                n.visits += 1
                n.value_sum += value
                value = -value

        # Pick the most-visited move at root; build analysis dict.
        visits = sorted(
            ((move, child.visits, child.avg_value(), child.prior)
             for move, child in root.children.items()),
            key=lambda t: t[1], reverse=True,
        )
        best_move = visits[0][0]
        top = [
            {"move": m.uci(), "visits": v, "value": float(q), "prior": float(p)}
            for m, v, q, p in visits[:3]
        ]
        return best_move, {"top": top, "simulations": simulations}
