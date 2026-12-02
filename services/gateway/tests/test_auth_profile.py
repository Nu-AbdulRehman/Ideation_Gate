from __future__ import annotations

from conftest import PROFILE, login, sql


def test_register_login_logout(make_client, dsn):
    c = make_client()
    r = c.post("/auth/register", json={"email": "A@X.io", "password": "pw-12345678"})
    assert r.status_code == 201
    r = c.post("/auth/login", json={"email": "a@x.io", "password": "pw-12345678"})
    assert r.status_code == 200
    cookie = c.cookies.get("session")
    assert cookie
    assert c.post("/auth/logout").status_code == 204
    # The hash is argon2id, never the password.
    (pw_hash,) = sql(dsn, "SELECT pw_hash FROM users")[0]
    assert pw_hash.startswith("$argon2id$") and "pw-12345678" not in pw_hash


def test_session_cookie_flags(make_client):
    c = make_client()
    c.post("/auth/register", json={"email": "f@x.io", "password": "pw-12345678"})
    r = c.post("/auth/login", json={"email": "f@x.io", "password": "pw-12345678"})
    header = r.headers["set-cookie"].lower()
    assert "httponly" in header and "samesite=lax" in header


def test_duplicate_email_and_wrong_password(make_client):
    c = make_client()
    body = {"email": "b@x.io", "password": "pw-12345678"}
    assert c.post("/auth/register", json=body).status_code == 201
    assert c.post("/auth/register", json=body).json()["error"] == "email_taken"
    bad = c.post("/auth/login", json={"email": "b@x.io", "password": "wrong-pass"})
    unknown = c.post("/auth/login", json={"email": "nobody@x.io", "password": "wrong-pass"})
    assert bad.status_code == unknown.status_code == 401
    assert bad.json() == unknown.json()  # no account enumeration


def test_unauthenticated_and_tampered_token(make_client):
    c = make_client()
    assert c.get("/profile").status_code == 401
    c.cookies.set("session", "eyJhbGciOiJub25lIn0.eyJzdWIiOiJ4In0.")
    assert c.get("/profile").status_code == 401


def test_profile_version_bumps_and_server_owns_ids(make_client):
    c = make_client()
    uid = login(c, profile=False)
    assert c.get("/profile").status_code == 404
    first = c.put("/profile", json={**PROFILE, "user_id": "someone-else", "version": 99}).json()
    assert first["version"] == 1 and first["user_id"] == uid
    second = c.put("/profile", json={**PROFILE, "hours_per_week": 20}).json()
    assert second["version"] == 2 and second["hours_per_week"] == 20
    assert c.get("/profile").json()["version"] == 2


def test_profile_validation(make_client):
    c = make_client()
    login(c, profile=False)
    r = c.put("/profile", json={**PROFILE, "compute": "supercomputer"})
    assert r.status_code == 422 and "compute" in r.json()["message"]


def test_health_touches_nothing_and_ready_checks_deps(make_client):
    c = make_client()
    assert c.get("/health").json() == {"status": "ok"}
    assert c.get("/ready").json() == {"status": "ready"}
