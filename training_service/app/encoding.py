"""Board encoding and move indexing for the policy-value network.

Encoding scheme (simplified AlphaZero-style):
- 14 planes per board:
    * 12 piece planes (6 piece types * 2 colours)
    * 1 plane for side-to-move
    * 1 plane for castling rights (occupied where any right is held)
- Returns shape (14, 8, 8) float32 tensor.

Move encoding:
- A move is represented as (from_square, to_square, promotion_index).
- We use a flat index in [0, 64*64*5) = [0, 20480) which is a superset of
  legal UCI moves. Illegal indices are simply not produced by training data.
"""
from __future__ import annotations

import numpy as np
import chess


NUM_PLANES = 14
BOARD_SIZE = 8
POLICY_SIZE = 64 * 64 * 5  # from * to * promotion(none, q, r, b, n)

_PROMO_INDEX = {
    None: 0,
    chess.QUEEN: 1,
    chess.ROOK: 2,
    chess.BISHOP: 3,
    chess.KNIGHT: 4,
}


def encode_board(board: chess.Board) -> np.ndarray:
    """Return a (14, 8, 8) float32 tensor representing `board`."""
    planes = np.zeros((NUM_PLANES, BOARD_SIZE, BOARD_SIZE), dtype=np.float32)

    for square, piece in board.piece_map().items():
        rank = chess.square_rank(square)
        file = chess.square_file(square)
        plane = (piece.piece_type - 1) + (0 if piece.color == chess.WHITE else 6)
        planes[plane, rank, file] = 1.0

    if board.turn == chess.WHITE:
        planes[12, :, :] = 1.0

    if (board.has_kingside_castling_rights(chess.WHITE)
            or board.has_queenside_castling_rights(chess.WHITE)
            or board.has_kingside_castling_rights(chess.BLACK)
            or board.has_queenside_castling_rights(chess.BLACK)):
        planes[13, :, :] = 1.0

    return planes


def move_to_index(move: chess.Move) -> int:
    promo = _PROMO_INDEX.get(move.promotion, 0)
    return move.from_square * 64 * 5 + move.to_square * 5 + promo


def index_to_move(idx: int) -> chess.Move:
    promo = idx % 5
    idx //= 5
    to_sq = idx % 64
    from_sq = idx // 64
    promo_piece = {1: chess.QUEEN, 2: chess.ROOK, 3: chess.BISHOP, 4: chess.KNIGHT}.get(promo)
    return chess.Move(from_sq, to_sq, promotion=promo_piece)


def uci_to_index(uci: str) -> int:
    return move_to_index(chess.Move.from_uci(uci))
