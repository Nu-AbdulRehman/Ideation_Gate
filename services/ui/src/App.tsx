import { useEffect, useState } from "react";
import { NavLink, Route, Routes, useNavigate } from "react-router-dom";
import { api, probeSession, SESSION_EVENT } from "./api";
import { Auth } from "./pages/Auth";
import { Discover } from "./pages/Discover";
import { Validate } from "./pages/Validate";
import { Compare, History, Versions } from "./pages/History";
import { ProfilePage } from "./pages/Profile";

export function App() {
  const nav = useNavigate();
  // null until the gateway answers: neither set of links shows, so nothing flickers.
  const [signedIn, setSignedIn] = useState<boolean | null>(null);
  useEffect(() => {
    let live = true;
    probeSession().then((v) => live && setSignedIn(v));
    const on = (e: Event) => setSignedIn((e as CustomEvent<boolean>).detail);
    window.addEventListener(SESSION_EVENT, on);
    return () => { live = false; window.removeEventListener(SESSION_EVENT, on); };
  }, []);
  return (
    <>
      <a className="skip-link" href="#main">Skip to main content</a>
      <header className="site-header">
      <nav className="row" aria-label="Main">
        <strong className="brand">Idea Gate</strong>
        <NavLink to="/discover">Discover</NavLink>
        <NavLink to="/validate">Validate</NavLink>
        <NavLink to="/history">History</NavLink>
        <NavLink to="/compare">Compare</NavLink>
        <NavLink to="/profile">Profile</NavLink>
        <span className="grow" />
        {signedIn === false && <>
          <NavLink to="/login">Log in</NavLink>
          <NavLink to="/register">Register</NavLink>
        </>}
        {signedIn && (
          <button className="link" onClick={() => api.logout().finally(() => nav("/login"))}>Log out</button>
        )}
      </nav>
      </header>
      <main id="main" tabIndex={-1}>
        <Routes>
          <Route path="/" element={<Auth mode="login" />} />
          <Route path="/login" element={<Auth mode="login" />} />
          <Route path="/register" element={<Auth mode="register" />} />
          <Route path="/profile" element={<ProfilePage />} />
          <Route path="/discover" element={<Discover />} />
          <Route path="/validate" element={<Validate />} />
          <Route path="/history" element={<History />} />
          <Route path="/ideas/:ideaId" element={<Versions />} />
          <Route path="/compare" element={<Compare />} />
        </Routes>
      </main>
    </>
  );
}
