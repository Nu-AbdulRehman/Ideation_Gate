// U1: register and log in. The session is an httpOnly cookie the browser can't read.
import { useState, type FormEvent } from "react";
import { useNavigate } from "react-router-dom";
import { api, ApiError } from "../api";

export function Auth({ mode }: { mode: "login" | "register" }) {
  const nav = useNavigate();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function submit(e: FormEvent) {
    e.preventDefault();
    setError("");
    setBusy(true);
    try {
      if (mode === "register") await api.register(email, password);
      await api.login(email, password);
      nav(mode === "register" ? "/profile" : "/discover");
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Can't reach the server");
    } finally {
      setBusy(false);
    }
  }

  return (
    <form className="panel narrow" onSubmit={submit}>
      <h1>{mode === "login" ? "Log in" : "Create an account"}</h1>
      <label>Email <input type="email" required value={email} onChange={(e) => setEmail(e.target.value)} /></label>
      <label>Password
        <input type="password" required minLength={8} maxLength={128} value={password}
               onChange={(e) => setPassword(e.target.value)} />
      </label>
      {error && <p role="alert" className="error">{error}</p>}
      <button disabled={busy}>{mode === "login" ? "Log in" : "Register"}</button>
    </form>
  );
}
