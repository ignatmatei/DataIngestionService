import bz2
import json
import logging
from pathlib import Path
from typing import Callable, Dict, List, Optional, Tuple

import chess
import chess.pgn

logger = logging.getLogger(__name__)

RESULT_MAP: Dict[str, Optional[float]] = {
    "1-0": 1.0,
    "0-1": 0.0,
    "1/2-1/2": 0.5,
}

# Maps time-control name -> predicate(base_seconds, increment_seconds) -> bool
_TC_PREDICATES: Dict[str, Callable[[int, int], bool]] = {
    "bullet":    lambda b, i: b + 40 * i < 180,
    "blitz":     lambda b, i: 180 <= b + 40 * i < 480,
    "rapid":     lambda b, i: 480 <= b + 40 * i < 1500,
    "classical": lambda b, i: b + 40 * i >= 1500,
}


def _parse_time_control(tc_str: str) -> Optional[Tuple[int, int]]:
    """Return (base_seconds, increment_seconds) or None if unparseable."""
    if not tc_str or tc_str in ("-", "?", ""):
        return None
    parts = tc_str.split("+")
    try:
        base = int(parts[0])
        inc = int(parts[1]) if len(parts) > 1 else 0
        return base, inc
    except (ValueError, IndexError):
        return None


def _matches_time_controls(tc_str: str, allowed: List[str]) -> bool:
    parsed = _parse_time_control(tc_str)
    if parsed is None:
        return False
    base, inc = parsed
    return any(_TC_PREDICATES.get(tc, lambda b, i: False)(base, inc) for tc in allowed)


def _game_to_positions(game: chess.pgn.Game, result: float) -> List[Dict]:
    """Yield one record per half-move: {fen, move (UCI), result (from mover's POV)}."""
    board = game.board()
    positions: List[Dict] = []
    for move in game.mainline_moves():
        side_result = result if board.turn == chess.WHITE else 1.0 - result
        positions.append({
            "fen": board.fen(),
            "move": move.uci(),
            "result": side_result,
        })
        board.push(move)
    return positions


def parse_bz2_pgn_file(
    filepath: Path,
    output_path: Path,
    min_elo: int = 0,
    max_elo: int = 9999,
    max_games: int = 10_000,
    time_controls: Optional[List[str]] = None,
    progress_callback: Optional[Callable[[int, int], None]] = None,
) -> Dict:
    """
    Read a bz2-compressed Lichess PGN, filter games, and write positions as JSONL.

    Each output line: {"fen": "...", "move": "e2e4", "result": 1.0}
    result is from the perspective of the side to move (1=win, 0=loss, 0.5=draw).
    """
    output_path.parent.mkdir(parents=True, exist_ok=True)
    games_processed = 0
    positions_extracted = 0

    with bz2.open(filepath, "rt", encoding="utf-8", errors="ignore") as pgn_fh, \
         open(output_path, "w", encoding="utf-8") as out_fh:

        while games_processed < max_games:
            try:
                game = chess.pgn.read_game(pgn_fh)
            except Exception as exc:
                logger.warning("Skipping unreadable game: %s", exc)
                continue

            if game is None:
                break

            headers = game.headers

            result = RESULT_MAP.get(headers.get("Result", ""))
            if result is None:
                continue

            try:
                white_elo = int(headers.get("WhiteElo", "0"))
                black_elo = int(headers.get("BlackElo", "0"))
            except ValueError:
                continue

            if not (min_elo <= white_elo <= max_elo and min_elo <= black_elo <= max_elo):
                continue

            if time_controls and not _matches_time_controls(
                headers.get("TimeControl", ""), time_controls
            ):
                continue

            positions = _game_to_positions(game, result)
            if not positions:
                continue

            for pos in positions:
                out_fh.write(json.dumps(pos, separators=(",", ":")) + "\n")
                positions_extracted += 1

            games_processed += 1

            if progress_callback and games_processed % 500 == 0:
                progress_callback(games_processed, positions_extracted)

    logger.info(
        "Parsing done: %d games, %d positions -> %s",
        games_processed, positions_extracted, output_path,
    )
    return {
        "games_processed": games_processed,
        "positions_extracted": positions_extracted,
        "output_file": str(output_path),
    }
