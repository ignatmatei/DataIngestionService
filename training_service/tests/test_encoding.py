import chess
import numpy as np

from app.encoding import (
    NUM_PLANES,
    encode_board,
    index_to_move,
    move_to_index,
    uci_to_index,
)


def test_encode_starting_position_shape():
    board = chess.Board()
    x = encode_board(board)
    assert x.shape == (NUM_PLANES, 8, 8)
    assert x.dtype == np.float32


def test_encode_starting_position_piece_counts():
    board = chess.Board()
    x = encode_board(board)
    # 8 pawns of each colour
    assert x[0].sum() == 8  # white pawns
    assert x[6].sum() == 8  # black pawns
    # Side-to-move plane is all 1 for white
    assert x[12].sum() == 64


def test_move_roundtrip():
    move = chess.Move.from_uci("e2e4")
    idx = move_to_index(move)
    assert index_to_move(idx).uci() == "e2e4"


def test_promotion_roundtrip():
    move = chess.Move.from_uci("e7e8q")
    idx = move_to_index(move)
    assert index_to_move(idx).uci() == "e7e8q"


def test_uci_helper_matches():
    assert uci_to_index("e2e4") == move_to_index(chess.Move.from_uci("e2e4"))
