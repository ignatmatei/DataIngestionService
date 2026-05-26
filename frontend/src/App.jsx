import React from "react";
import { Outlet, Link, useNavigate } from "react-router-dom";
import { getToken, getUsername, setToken, setUsername } from "./api/client.js";

export default function App() {
  const navigate = useNavigate();
  const token = getToken();
  const username = getUsername();

  function logout() {
    setToken(null);
    setUsername(null);
    navigate("/login");
  }

  return (
    <>
      <nav>
        <Link to="/play">ML-chess</Link>
        {token && <Link to="/history">History</Link>}
        <div className="spacer" />
        {token ? (
          <>
            <span>Hi, {username}</span>
            <a href="#" onClick={(e) => { e.preventDefault(); logout(); }}>Logout</a>
          </>
        ) : (
          <>
            <Link to="/login">Login</Link>
            <Link to="/register">Register</Link>
          </>
        )}
      </nav>
      <main>
        <Outlet />
      </main>
    </>
  );
}
