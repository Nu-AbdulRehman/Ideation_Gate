import { NavLink, Route, Routes, useNavigate } from "react-router-dom";
import { api } from "./api";
import { Auth } from "./pages/Auth";
import { Discover } from "./pages/Discover";
import { Compare, History, Versions } from "./pages/History";
import { ProfilePage } from "./pages/Profile";

// Member 2 owns these screens (M1 implementation tasks 12–14). Replace the placeholder.
const Member2 = ({ what }: { what: string }) => <p className="panel">{what}: built by Member 2.</p>;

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
          <Route path="/validate" element={<Member2 what="Validate + clarifying question (U5)" />} />
          <Route path="/history" element={<History />} />
          <Route path="/ideas/:ideaId" element={<Versions />} />
          <Route path="/compare" element={<Compare />} />
        </Routes>
      </main>
    </>
  );
}
