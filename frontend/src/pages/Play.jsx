import React, { useEffect, useMemo, useState } from "react";
import { Chessboard } from "react-chessboard";
import { Chess } from "chess.js";
import { useNavigate } from "react-router-dom";
import { api, getToken } from "../api/client.js";

const DIFFICULTY_OPTIONS = [
  { label: "Easy (100 sims)", value: 100 },
  { label: "Medium (400 sims)", value: 400 },
  { label: "Hard (1600 sims)", value: 1600 },
  { label: "Expert (6400 sims)", value: 6400 },
];

export default function Play() {
  const navigate = useNavigate();
  const [game] = useState(() => new Chess());
  const [fen, setFen] = useState(game.fen());
  const [gameId, setGameId] = useState(null);
  const [difficulty, setDifficulty] = useState(100);
  const [userColor, setUserColor] = useState("white");
  const [thinking, setThinking] = useState(false);
  const [analysis, setAnalysis] = useState(null);
  const [status, setStatus] = useState("Start a game!");
  const [error, setError] = useState(null);

  useEffect(() => {
    if (!getToken()) navigate("/login");
  }, [navigate]);

  async function startGame() {
    setError(null);
    setAnalysis(null);
    try {
      const g = await api.createGame(difficulty, userColor);
      setGameId(g.id);
      const fresh = new Chess();
      game.load(fresh.fen());
      setFen(game.fen());
      setStatus(`Game #${g.id} started. ${userColor === "white" ? "Your move." : "Bot is thinking..."}`);
      if (userColor === "black") {
        await askBot();
      }
    } catch (err) {
      setError(err.message);
    }
  }

  async function askBot() {
    if (!gameId) return;
    setThinking(true);
    try {
      const res = await api.requestMove(gameId, game.fen(), difficulty);
      const move = game.move({
        from: res.move.substring(0, 2),
        to: res.move.substring(2, 4),
        promotion: res.move.length > 4 ? res.move[4] : undefined,
      });
      if (!move) throw new Error(`Bot returned illegal move: ${res.move}`);
      setFen(game.fen());
      setAnalysis(res.analysis);
      updateStatus();
    } catch (err) {
      setError(err.message);
    } finally {
      setThinking(false);
    }
  }

  function updateStatus() {
    if (game.isCheckmate()) {
      const winner = game.turn() === "w" ? "Black" : "White";
      setStatus(`Checkmate. ${winner} wins.`);
      finishGame(winner.toLowerCase() === userColor ? "win" : "loss");
    } else if (game.isDraw()) {
      setStatus("Draw.");
      finishGame("draw");
    } else if (game.isCheck()) {
      setStatus("Check!");
    } else {
      setStatus(`${game.turn() === "w" ? "White" : "Black"} to move.`);
    }
  }

  async function finishGame(result) {
    if (!gameId) return;
    try {
      await api.finishGame(gameId, result, game.pgn(), game.fen());
    } catch (err) {
      setError(err.message);
    }
  }

  function onDrop(source, target, piece) {
    if (!gameId || thinking) return false;
    const userTurn = (game.turn() === "w" && userColor === "white")
      || (game.turn() === "b" && userColor === "black");
    if (!userTurn) return false;

    const move = game.move({
      from: source,
      to: target,
      promotion: "q",
    });
    if (!move) return false;
    setFen(game.fen());
    updateStatus();
    if (!game.isGameOver()) {
      setTimeout(askBot, 100);
    }
    return true;
  }

  const board = useMemo(() => (
    <Chessboard
      position={fen}
      onPieceDrop={onDrop}
      boardOrientation={userColor}
      arePiecesDraggable={!thinking && !!gameId}
      boardWidth={520}
    />
  ), [fen, thinking, gameId, userColor]);

  return (
    <div className="row">
      <div className="col" style={{ maxWidth: 540 }}>
        {board}
      </div>
      <div className="col">
        <div className="card">
          <h3>Game controls</h3>
          <div>
            <label>Difficulty</label><br />
            <select value={difficulty} disabled={!!gameId}
                    onChange={(e) => setDifficulty(Number(e.target.value))}>
              {DIFFICULTY_OPTIONS.map((o) => (
                <option key={o.value} value={o.value}>{o.label}</option>
              ))}
            </select>
          </div>
          <div style={{ marginTop: 8 }}>
            <label>Play as</label><br />
            <select value={userColor} disabled={!!gameId}
                    onChange={(e) => setUserColor(e.target.value)}>
              <option value="white">White</option>
              <option value="black">Black</option>
            </select>
          </div>
          <button style={{ marginTop: 12 }} onClick={startGame}>
            {gameId ? "Restart" : "Start game"}
          </button>
          <p>{status}</p>
          {thinking && <p>Bot is thinking...</p>}
          {error && <div className="error">{error}</div>}
        </div>
        {analysis && analysis.top && (
          <div className="card">
            <h3>Last move analysis</h3>
            <ul className="analysis-list">
              {analysis.top.map((m, i) => (
                <li key={i}>
                  {m.move} — visits {m.visits}, value {m.value.toFixed(2)}
                </li>
              ))}
            </ul>
          </div>
        )}
      </div>
    </div>
  );
}
