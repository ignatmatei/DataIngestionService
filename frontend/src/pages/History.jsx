import React, { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { api, getToken } from "../api/client.js";

export default function History() {
  const [games, setGames] = useState([]);
  const [stats, setStats] = useState(null);
  const [error, setError] = useState(null);
  const navigate = useNavigate();

  useEffect(() => {
    if (!getToken()) {
      navigate("/login");
      return;
    }
    (async () => {
      try {
        const me = await api.me();
        const [gs, st] = await Promise.all([api.listGames(), api.stats(me.id)]);
        setGames(gs);
        setStats(st);
      } catch (err) {
        setError(err.message);
      }
    })();
  }, [navigate]);

  return (
    <div>
      <h2>Your history</h2>
      {error && <div className="error">{error}</div>}
      {stats && (
        <div className="card">
          <h3>Statistics</h3>
          <p>Wins: {stats.wins} &nbsp; Losses: {stats.losses}
             &nbsp; Draws: {stats.draws} &nbsp; Elo: {stats.elo}</p>
        </div>
      )}
      <div className="card">
        <h3>Past games</h3>
        <table>
          <thead>
            <tr>
              <th>#</th><th>Started</th><th>Difficulty</th>
              <th>Colour</th><th>Result</th>
            </tr>
          </thead>
          <tbody>
            {games.map((g) => (
              <tr key={g.id}>
                <td>{g.id}</td>
                <td>{new Date(g.started_at).toLocaleString()}</td>
                <td>{g.difficulty}</td>
                <td>{g.user_color}</td>
                <td>{g.result ?? "in progress"}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
