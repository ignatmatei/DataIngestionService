import chess
import torch

from app.mcts import MCTS
from app.model import PolicyValueNet


def test_mcts_returns_legal_move():
    model = PolicyValueNet(num_blocks=1, filters=8)
    model.eval()
    searcher = MCTS(model, torch.device("cpu"))
    board = chess.Board()
    move, analysis = searcher.search(board, simulations=8)
    assert move in board.legal_moves
    assert "top" in analysis
    assert analysis["simulations"] == 8


def test_mcts_terminal_position_raises():
    model = PolicyValueNet(num_blocks=1, filters=8)
    model.eval()
    searcher = MCTS(model, torch.device("cpu"))
    # Fool's mate
    board = chess.Board()
    board.push_san("f3")
    board.push_san("e5")
    board.push_san("g4")
    board.push_san("Qh4#")
    assert board.is_game_over()

    import pytest
    with pytest.raises(ValueError):
        searcher.search(board, simulations=4)
