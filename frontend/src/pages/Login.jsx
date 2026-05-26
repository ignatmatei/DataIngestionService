import React, { useState } from "react";
import { useNavigate } from "react-router-dom";
import { api, setToken, setUsername } from "../api/client.js";

export default function Login() {
  const [username, setU] = useState("");
  const [password, setP] = useState("");
  const [error, setError] = useState(null);
  const navigate = useNavigate();

  async function submit(e) {
    e.preventDefault();
    setError(null);
    try {
      const res = await api.login(username, password);
      setToken(res.access_token);
      setUsername(res.username);
      navigate("/play");
    } catch (err) {
      setError(err.message);
    }
  }

  return (
    <div className="card" style={{ maxWidth: 400, margin: "0 auto" }}>
      <h2>Login</h2>
      <form onSubmit={submit}>
        <div>
          <label>Username</label><br />
          <input value={username} onChange={(e) => setU(e.target.value)} />
        </div>
        <div style={{ marginTop: 8 }}>
          <label>Password</label><br />
          <input type="password" value={password}
                 onChange={(e) => setP(e.target.value)} />
        </div>
        {error && <div className="error">{error}</div>}
        <button style={{ marginTop: 12 }} type="submit">Login</button>
      </form>
    </div>
  );
}
