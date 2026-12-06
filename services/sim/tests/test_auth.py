"""Sign-in: hashing, tokens, the API guard (HTTP + WebSocket), login rate limit and config."""

from __future__ import annotations

import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from kerbiq.api.app import create_app
from kerbiq.api.auth import AuthConfig, auth_from_env, hash_password, verify_password

ROOT = Path(__file__).resolve().parents[3]
PW = "correct horse battery"  # test-only credential


@pytest.fixture()
def secured(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("KERBIQ_AUTH_USER", "planner")
    monkeypatch.setenv("KERBIQ_AUTH_PASSWORD_HASH", hash_password(PW))
    monkeypatch.setenv("KERBIQ_AUTH_SECRET", "test-secret-not-for-production")


def _login(c: TestClient, user: str = "planner", pw: str = PW) -> str:
    r = c.post("/auth/login", json={"username": user, "password": pw})
    assert r.status_code == 200, r.text
    token: str = r.json()["token"]
    return token


def test_password_hash_roundtrip_and_salting() -> None:
    a, b = hash_password(PW), hash_password(PW)
    assert a != b and a.startswith("scrypt:")
    assert verify_password(PW, a) and not verify_password(PW + "x", a)
    assert not verify_password(PW, "not-a-hash") and not verify_password(PW, "md5:1:1:1:a:b")


def test_tokens_expire_and_reject_tampering() -> None:
    cfg = AuthConfig("planner", hash_password(PW), b"k", ttl_s=60)
    tok, exp = cfg.issue(now=1000)
    assert exp == 1060 and cfg.check(tok, now=1059) == "planner"
    assert cfg.check(tok, now=1061) is None
    payload, sig = tok.split(".")
    assert cfg.check(payload + "." + sig[:-2] + "AA", now=1000) is None
    assert AuthConfig("planner", "h", b"other", 60).check(tok, now=1000) is None
    assert AuthConfig("someone", "h", b"k", 60).check(tok, now=1000) is None
    assert cfg.check("garbage", now=1000) is None


def test_disabled_without_env_and_half_config_refuses(monkeypatch: pytest.MonkeyPatch) -> None:
    for k in ("KERBIQ_AUTH_USER", "KERBIQ_AUTH_PASSWORD_HASH", "KERBIQ_AUTH_SECRET"):
        monkeypatch.delenv(k, raising=False)
    assert auth_from_env(12) is None
    monkeypatch.setenv("KERBIQ_AUTH_USER", "planner")
    with pytest.raises(RuntimeError, match="half-configured"):
        auth_from_env(12)


def test_open_api_when_disabled(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("KERBIQ_AUTH_USER", raising=False)
    monkeypatch.delenv("KERBIQ_AUTH_PASSWORD_HASH", raising=False)
    with TestClient(create_app(root=ROOT, runs_dir=tmp_path)) as c:
        assert c.get("/auth/status").json() == {"enabled": False, "username": None}
        assert c.get("/scenarios").status_code == 200
        assert c.post("/auth/login", json={"username": "x", "password": "y"}).status_code == 404


def test_guard_protects_every_route_but_health(tmp_path: Path, secured: None) -> None:
    with TestClient(create_app(root=ROOT, runs_dir=tmp_path)) as c:
        assert c.get("/health").status_code == 200
        for path in (
            "/scenarios",
            "/runs",
            "/network",
            "/copilot/status",
            "/openapi.json",
            "/demo",
        ):
            r = c.get(path)
            assert r.status_code == 401 and r.headers["www-authenticate"] == "Bearer", path
        assert c.post("/copilot/chat", json={"message": "hi"}).status_code == 401
        assert c.post("/runs", json={"scenario_name": "baseline"}).status_code == 401
        assert c.get("/auth/status").json() == {"enabled": True, "username": None}

        bad = c.post("/auth/login", json={"username": "planner", "password": "wrong password"})
        assert bad.status_code == 401 and bad.json()["detail"] == "Invalid username or password"
        unknown = c.post("/auth/login", json={"username": "admin", "password": PW})
        assert unknown.json()["detail"] == bad.json()["detail"]  # no username enumeration

        tok = _login(c)
        h = {"Authorization": f"Bearer {tok}"}
        assert c.get("/scenarios", headers=h).status_code == 200
        assert c.get("/auth/status", headers=h).json() == {"enabled": True, "username": "planner"}
        assert (
            c.get("/scenarios", headers={"Authorization": "Bearer " + tok[:-3] + "xyz"}).status_code
            == 401
        )


def test_cors_headers_on_401_and_preflight_allowed(tmp_path: Path, secured: None) -> None:
    with TestClient(create_app(root=ROOT, runs_dir=tmp_path)) as c:
        o = {"Origin": "http://localhost:3000"}
        r = c.get("/runs", headers=o)
        assert (
            r.status_code == 401
            and r.headers["access-control-allow-origin"] == "http://localhost:3000"
        )
        pre = c.options(
            "/runs",
            headers={
                **o,
                "Access-Control-Request-Method": "GET",
                "Access-Control-Request-Headers": "authorization",
            },
        )
        assert pre.status_code == 200


def test_cors_origin_from_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("KERBIQ_CORS_ORIGINS", "https://kerbiq.vercel.app/, https://x.example")
    with TestClient(create_app(root=ROOT, runs_dir=tmp_path)) as c:
        r = c.get("/health", headers={"Origin": "https://kerbiq.vercel.app"})
        assert r.headers["access-control-allow-origin"] == "https://kerbiq.vercel.app"
        assert (
            "access-control-allow-origin"
            not in c.get("/health", headers={"Origin": "https://evil.example"}).headers
        )


def test_websocket_needs_token(tmp_path: Path, secured: None) -> None:
    with TestClient(create_app(root=ROOT, runs_dir=tmp_path)) as c:
        with pytest.raises(WebSocketDisconnect) as ei, c.websocket_connect("/ws/runs/nope"):
            pass
        assert ei.value.code == 1008
        tok = _login(c)
        with c.websocket_connect(f"/ws/runs/nope?token={tok}") as ws:
            assert ws.receive_json() == {"error": "Run not found"}


def test_login_rate_limited(tmp_path: Path, secured: None) -> None:
    with TestClient(create_app(root=ROOT, runs_dir=tmp_path)) as c:
        codes = [
            c.post("/auth/login", json={"username": "planner", "password": "nope nope"}).status_code
            for _ in range(6)
        ]
    assert codes == [401] * 5 + [429]


def test_token_expiry_enforced_by_api(
    tmp_path: Path, secured: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    with TestClient(create_app(root=ROOT, runs_dir=tmp_path)) as c:
        tok = _login(c)
        real = time.time
        monkeypatch.setattr("kerbiq.api.auth.time.time", lambda: real() + 13 * 3600)
        assert c.get("/scenarios", headers={"Authorization": f"Bearer {tok}"}).status_code == 401


def test_hash_survives_shell_and_compose_env_files() -> None:
    h = hash_password(PW)
    assert "$" not in h and " " not in h and "'" not in h and '"' not in h


def test_successful_sign_ins_do_not_lock_out(tmp_path: Path, secured: None) -> None:
    with TestClient(create_app(root=ROOT, runs_dir=tmp_path)) as c:
        for _ in range(8):
            _login(c)  # well over the 5-attempt limit: all succeed
        for _ in range(5):
            c.post("/auth/login", json={"username": "planner", "password": "bad bad bad"})
        r = c.post("/auth/login", json={"username": "planner", "password": PW})
    assert r.status_code == 429  # after 5 failures even the right password waits
