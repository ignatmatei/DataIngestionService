// Single place to talk to the API Gateway.

const API_BASE = import.meta.env.VITE_API_BASE || "/api/v1";
const WS_BASE = import.meta.env.VITE_WS_BASE || (
  (window.location.protocol === "https:" ? "wss://" : "ws://") + window.location.host
);

export function getToken() {
  return localStorage.getItem("token");
}

export function setToken(t) {
  if (t) localStorage.setItem("token", t);
  else localStorage.removeItem("token");
}

export function getUsername() {
  return localStorage.getItem("username");
}

export function setUsername(u) {
  if (u) localStorage.setItem("username", u);
  else localStorage.removeItem("username");
}

async function request(method, path, body) {
  const headers = { "Content-Type": "application/json" };
  const token = getToken();
  if (token) headers["Authorization"] = `Bearer ${token}`;

  const res = await fetch(`${API_BASE}${path}`, {
    method,
    headers,
    body: body ? JSON.stringify(body) : undefined,
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(data.detail || `HTTP ${res.status}`);
  return data;
}

export const api = {
  register: (username, password) =>
    request("POST", "/auth/register", { username, password }),
  login: (username, password) =>
    request("POST", "/auth/login", { username, password }),
  me: () => request("GET", "/auth/me"),
  createGame: (difficulty, user_color) =>
    request("POST", "/games", { difficulty, user_color }),
  listGames: () => request("GET", "/games"),
  finishGame: (id, result, pgn, final_fen) =>
    request("POST", `/games/${id}/finish`, { result, pgn, final_fen }),
  requestMove: (gameId, fen, simulations) =>
    request("POST", `/games/${gameId}/move`, { fen, simulations }),
  stats: (userId) => request("GET", `/users/${userId}/stats`),
};

export function openGameSocket(gameId) {
  const token = getToken();
  return new WebSocket(`${WS_BASE}/ws/game/${gameId}?token=${encodeURIComponent(token || "")}`);
}
