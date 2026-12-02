// U1: the student profile (G§2.1). Saving bumps the server-side version.
import { useEffect, useState, type FormEvent } from "react";
import { api, ApiError, type Profile } from "../api";

const EMPTY: Profile = {
  skills: [], hours_per_week: 10, weeks_available: 12, team_size: 1,
  compute: "laptop", goal: "course_project", interests: [],
};

// Same bounds as libs/contracts StudentProfile, so the user sees the problem before a 422.
export function validateProfile(p: Profile): Record<string, string> {
  const errs: Record<string, string> = {};
  const range = (k: keyof Profile, v: number, lo: number, hi: number, int = false) => {
    if (!Number.isFinite(v) || v < lo || v > hi || (int && !Number.isInteger(v)))
      errs[k] = `between ${lo} and ${hi}${int ? " (whole number)" : ""}`;
  };
  range("hours_per_week", p.hours_per_week, 1, 100);
  range("weeks_available", p.weeks_available, 1, 104);
  range("team_size", p.team_size, 1, 10, true);
  if (p.skills.length === 0) errs.skills = "add at least one skill";
  if (p.skills.length > 50) errs.skills = "at most 50";
  if (p.interests.length > 50) errs.interests = "at most 50";
  return errs;
}

const tags = (s: string) => [...new Set(s.split(",").map((t) => t.trim().toLowerCase()).filter(Boolean))];

export function ProfileForm({ initial, onSave }: { initial: Profile; onSave: (p: Profile) => Promise<Profile> }) {
  const [p, setP] = useState(initial);
  const [skills, setSkills] = useState(initial.skills.join(", "));
  const [interests, setInterests] = useState(initial.interests.join(", "));
  const [errs, setErrs] = useState<Record<string, string>>({});
  const [msg, setMsg] = useState("");

  async function submit(e: FormEvent) {
    e.preventDefault();
    const next = { ...p, skills: tags(skills), interests: tags(interests) };
    const found = validateProfile(next);
    setErrs(found);
    setMsg("");
    if (Object.keys(found).length) return;
    try {
      const saved = await onSave(next);
      setP(saved);
      setMsg(`Saved, version ${saved.version}`);
    } catch (err) {
      setMsg(err instanceof ApiError ? err.message : "Can't reach the server");
    }
  }

  const n = (k: "hours_per_week" | "weeks_available" | "team_size") => (
    <label>{k.replace(/_/g, " ")}
      <input type="number" aria-label={k} value={p[k]} onChange={(e) => setP({ ...p, [k]: e.target.valueAsNumber })} />
      {errs[k] && <span className="error">{errs[k]}</span>}
    </label>
  );

  return (
    <form className="panel narrow" onSubmit={submit} noValidate>
      <h1>Your profile</h1>
      <label>Skills (comma separated)
        <input aria-label="skills" value={skills} onChange={(e) => setSkills(e.target.value)} />
        {errs.skills && <span className="error">{errs.skills}</span>}
      </label>
      {n("hours_per_week")}{n("weeks_available")}{n("team_size")}
      <label>Compute
        <select value={p.compute} onChange={(e) => setP({ ...p, compute: e.target.value as Profile["compute"] })}>
          <option value="laptop">laptop</option><option value="free_gpu">free GPU</option><option value="paid">paid</option>
        </select>
      </label>
      <label>Goal
        <select value={p.goal} onChange={(e) => setP({ ...p, goal: e.target.value as Profile["goal"] })}>
          <option value="startup">startup</option><option value="portfolio">portfolio</option>
          <option value="course_project">course project</option>
        </select>
      </label>
      <label>Interests (comma separated)
        <input aria-label="interests" value={interests} onChange={(e) => setInterests(e.target.value)} />
      </label>
      <button>Save</button>
      {msg && <p role="status">{msg}</p>}
    </form>
  );
}

export function ProfilePage() {
  const [initial, setInitial] = useState<Profile | null>(null);
  useEffect(() => {
    api.getProfile().then(setInitial).catch(() => setInitial(EMPTY)); // 404 = no profile yet
  }, []);
  return initial ? <ProfileForm initial={initial} onSave={api.putProfile} /> : <p>Loading…</p>;
}
