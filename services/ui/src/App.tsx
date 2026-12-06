import { NavLink, Route, Routes, useNavigate } from "react-router-dom";
import { api } from "./api";
import { Auth } from "./pages/Auth";
import { Discover } from "./pages/Discover";
import { Validate } from "./pages/Validate";
import { Compare, History, Versions } from "./pages/History";
import { ProfilePage } from "./pages/Profile";

export function App() {
  const nav = useNavigate();
  return (
    <>
      <nav className="row">
        <strong>Idea Gate</strong>
        <NavLink to="/discover">Discover</NavLink>
        <NavLink to="/validate">Validate</NavLink>
        <NavLink to="/history">History</NavLink>
        <NavLink to="/compare">Compare</NavLink>
        <NavLink to="/profile">Profile</NavLink>
        <span className="grow" />
        <NavLink to="/login">Log in</NavLink>
        <NavLink to="/register">Register</NavLink>
        <button className="link" onClick={() => api.logout().finally(() => nav("/login"))}>Log out</button>
      </nav>
      <main>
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
