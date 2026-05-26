import io
import json
import tempfile
from pathlib import Path

import chess.pgn
import pytest

from app.services.parser import (
    RESULT_MAP,
    _game_to_positions,
    _matches_time_controls,
    _parse_time_control,
    parse_bz2_pgn_file,
)

SAMPLE_PGN = """\
[Event "Rated Blitz game"]
[Site "https://lichess.org/abc1"]
[White "alice"]
[Black "bob"]
[Result "1-0"]
[WhiteElo "1600"]
[BlackElo "1550"]
[TimeControl "300+3"]

1. e4 e5 2. Nf3 Nc6 3. Bc4 1-0

[Event "Rated Blitz game"]
[Site "https://lichess.org/abc2"]
[White "carol"]
[Black "dave"]
[Result "1/2-1/2"]
[WhiteElo "900"]
[BlackElo "920"]
[TimeControl "300+3"]

1. d4 d5 2. c4 1/2-1/2
"""


def _make_bz2(content: str, path: Path) -> None:
    import bz2
    path.write_bytes(bz2.compress(content.encode()))


# --- _parse_time_control ---

def test_parse_tc_with_increment():
    assert _parse_time_control("300+5") == (300, 5)


def test_parse_tc_no_increment():
    assert _parse_time_control("600") == (600, 0)


def test_parse_tc_invalid():
    assert _parse_time_control("-") is None
    assert _parse_time_control("") is None


# --- _matches_time_controls ---

def test_blitz_match():
    assert _matches_time_controls("300+0", ["blitz"])


def test_bullet_match():
    assert _matches_time_controls("60+0", ["bullet"])


def test_no_match():
    assert not _matches_time_controls("300+0", ["classical"])


# --- _game_to_positions ---

def test_game_to_positions_count():
    pgn_io = io.StringIO(SAMPLE_PGN)
    game = chess.pgn.read_game(pgn_io)
    positions = _game_to_positions(game, 1.0)
    # 5 half-moves: e4, e5, Nf3, Nc6, Bc4
    assert len(positions) == 5


def test_game_to_positions_fields():
    pgn_io = io.StringIO(SAMPLE_PGN)
    game = chess.pgn.read_game(pgn_io)
    positions = _game_to_positions(game, 1.0)
    for p in positions:
        assert "fen" in p
        assert "move" in p
        assert "result" in p


def test_game_to_positions_first_move():
    pgn_io = io.StringIO(SAMPLE_PGN)
    game = chess.pgn.read_game(pgn_io)
    positions = _game_to_positions(game, 1.0)
    assert positions[0]["move"] == "e2e4"


def test_result_perspective_flip():
    """Black's positions should have result = 1 - white_result."""
    pgn_io = io.StringIO(SAMPLE_PGN)
    game = chess.pgn.read_game(pgn_io)
    positions = _game_to_positions(game, 1.0)
    # Index 0 = white to move (result 1.0), index 1 = black to move (result 0.0)
    assert positions[0]["result"] == 1.0
    assert positions[1]["result"] == 0.0


# --- RESULT_MAP ---

def test_result_map_values():
    assert RESULT_MAP["1-0"] == 1.0
    assert RESULT_MAP["0-1"] == 0.0
    assert RESULT_MAP["1/2-1/2"] == 0.5
    assert RESULT_MAP.get("*") is None


# --- parse_bz2_pgn_file ---

def test_parse_bz2_full(tmp_path):
    bz2_path = tmp_path / "test.pgn.bz2"
    _make_bz2(SAMPLE_PGN, bz2_path)
    out = tmp_path / "out.jsonl"

    result = parse_bz2_pgn_file(
        filepath=bz2_path,
        output_path=out,
        min_elo=0,
        max_elo=9999,
        max_games=100,
    )

    assert result["games_processed"] == 2
    assert result["positions_extracted"] > 0
    assert out.exists()

    lines = out.read_text().strip().splitlines()
    assert len(lines) == result["positions_extracted"]
    for line in lines:
        obj = json.loads(line)
        assert "fen" in obj and "move" in obj and "result" in obj


def test_parse_bz2_elo_filter(tmp_path):
    bz2_path = tmp_path / "test.pgn.bz2"
    _make_bz2(SAMPLE_PGN, bz2_path)
    out = tmp_path / "out.jsonl"

    result = parse_bz2_pgn_file(
        filepath=bz2_path,
        output_path=out,
        min_elo=1500,
        max_elo=9999,
        max_games=100,
    )
    # Only the 1600/1550 game should pass; the 900/920 game is filtered
    assert result["games_processed"] == 1


def test_parse_bz2_max_games(tmp_path):
    bz2_path = tmp_path / "test.pgn.bz2"
    _make_bz2(SAMPLE_PGN, bz2_path)
    out = tmp_path / "out.jsonl"

    result = parse_bz2_pgn_file(
        filepath=bz2_path,
        output_path=out,
        min_elo=0,
        max_elo=9999,
        max_games=1,
    )
    assert result["games_processed"] == 1


def test_parse_bz2_time_control_filter(tmp_path):
    bz2_path = tmp_path / "test.pgn.bz2"
    _make_bz2(SAMPLE_PGN, bz2_path)
    out = tmp_path / "out.jsonl"

    result = parse_bz2_pgn_file(
        filepath=bz2_path,
        output_path=out,
        min_elo=0,
        max_elo=9999,
        max_games=100,
        time_controls=["classical"],  # 300+3 is blitz, so nothing passes
    )
    assert result["games_processed"] == 0
