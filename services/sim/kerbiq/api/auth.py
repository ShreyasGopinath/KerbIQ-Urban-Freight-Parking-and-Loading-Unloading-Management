"""Single-account sign-in for the API.

Credentials come from the environment only (never from files in the repo):
- ``KERBIQ_AUTH_USER``           the one username allowed to sign in
- ``KERBIQ_AUTH_PASSWORD_HASH``  scrypt hash from ``scripts/add_user.py`` (no plain passwords)
- ``KERBIQ_AUTH_SECRET``         key that signs session tokens (random per start if unset, which
                                  signs everyone out on restart)

If neither user nor hash is set, sign-in is disabled (local development, tests, Docker demo).
If only one is set the API refuses to start: a half-configured deployment must not run open.

Every HTTP and WebSocket route requires a valid token except ``/health``, ``/auth/login`` and
``/auth/status`` (and CORS preflight). HTTP sends ``Authorization: Bearer <token>``; WebSockets,
which cannot set headers from a browser, pass ``?token=``.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import logging
import os
import secrets
import time
from collections.abc import Awaitable, Callable, MutableMapping
from dataclasses import dataclass
from typing import Any
from urllib.parse import parse_qs

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from kerbiq.api.ratelimit import RateLimiter

log = logging.getLogger("kerbiq.auth")

# scrypt cost (OWASP-recommended minimum: N=2^14, r=8, p=1). Cryptographic constants.
_N, _R, _P, _DKLEN = 2**14, 8, 1, 32
PUBLIC_PATHS = {"/health", "/auth/login", "/auth/status"}

Scope = MutableMapping[str, Any]
Receive = Callable[[], Awaitable[MutableMapping[str, Any]]]
Send = Callable[[MutableMapping[str, Any]], Awaitable[None]]
ASGIApp = Callable[[Scope, Receive, Send], Awaitable[None]]


def _b64(b: bytes) -> str:
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode()


def _unb64(s: str) -> bytes:
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


def hash_password(password: str, salt: bytes | None = None) -> str:
    """Encode a password as ``scrypt:N:r:p:salt:hash`` (salt random per hash).

    ``:`` separators, not ``$``: shells and Docker Compose env files expand ``$16384``.
    """
    salt = salt or secrets.token_bytes(16)
    dk = hashlib.scrypt(password.encode(), salt=salt, n=_N, r=_R, p=_P, dklen=_DKLEN)
    return f"scrypt:{_N}:{_R}:{_P}:{_b64(salt)}:{_b64(dk)}"


def verify_password(password: str, encoded: str) -> bool:
    """Constant-time check of a password against an encoded hash; malformed hashes never match."""
    try:
        algo, n, r, p, salt, want = encoded.split(":")
        if algo != "scrypt":
            return False
        dk = hashlib.scrypt(
            password.encode(),
            salt=_unb64(salt),
            n=int(n),
            r=int(r),
            p=int(p),
            dklen=len(_unb64(want)),
        )
        return hmac.compare_digest(dk, _unb64(want))
    except (ValueError, TypeError):
        return False


@dataclass(frozen=True)
class AuthConfig:
    """The one allowed account and the token signing key."""

    user: str
    password_hash: str
    secret: bytes
    ttl_s: float

    def issue(self, now: float | None = None) -> tuple[str, int]:
        exp = int((now if now is not None else time.time()) + self.ttl_s)
        payload = json.dumps({"u": self.user, "exp": exp}, separators=(",", ":")).encode()
        sig = hmac.new(self.secret, payload, hashlib.sha256).digest()
        return f"{_b64(payload)}.{_b64(sig)}", exp

    def check(self, token: str, now: float | None = None) -> str | None:
        """Username if the token is authentic, unexpired and for the configured user."""
        try:
            p64, s64 = token.split(".")
            payload = _unb64(p64)
            want = hmac.new(self.secret, payload, hashlib.sha256).digest()
            if not hmac.compare_digest(want, _unb64(s64)):
                return None
            data = json.loads(payload)
        except (ValueError, TypeError):
            return None
        if data.get("u") != self.user or float(data.get("exp", 0)) < (
            now if now is not None else time.time()
        ):
            return None
        return str(data["u"])


def auth_from_env(ttl_h: float) -> AuthConfig | None:
    """Build the config from environment variables; None means sign-in is disabled."""
    user = os.environ.get("KERBIQ_AUTH_USER", "").strip()
    pw_hash = os.environ.get("KERBIQ_AUTH_PASSWORD_HASH", "").strip()
    if not user and not pw_hash:
        return None
    if not user or not pw_hash or not pw_hash.startswith("scrypt:"):
        raise RuntimeError(
            "Sign-in is half-configured: set both KERBIQ_AUTH_USER and KERBIQ_AUTH_PASSWORD_HASH "
            "(from scripts/add_user.py), or neither."
        )
    secret_s = os.environ.get("KERBIQ_AUTH_SECRET", "").strip()
    if not secret_s:
        log.warning("KERBIQ_AUTH_SECRET not set: using a random key; sessions end on restart.")
    secret = secret_s.encode() if secret_s else secrets.token_bytes(32)
    return AuthConfig(user=user, password_hash=pw_hash, secret=secret, ttl_s=ttl_h * 3600.0)


def _bearer(headers: list[tuple[bytes, bytes]]) -> str | None:
    for k, v in headers:
        if k.lower() == b"authorization":
            val = v.decode("latin-1")
            if val.lower().startswith("bearer "):
                return val[7:].strip()
    return None


class AuthMiddleware:
    """Pure ASGI guard for HTTP and WebSocket scopes (BaseHTTPMiddleware does not see sockets)."""

    def __init__(self, app: ASGIApp, config: AuthConfig | None) -> None:
        self.app, self.config = app, config

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        kind = scope.get("type")
        if self.config is None or kind not in ("http", "websocket"):
            await self.app(scope, receive, send)
            return
        if scope.get("path") in PUBLIC_PATHS or (
            kind == "http" and scope.get("method") == "OPTIONS"
        ):
            await self.app(scope, receive, send)
            return
        token = _bearer(scope.get("headers", []))
        if token is None and kind == "websocket":
            token = (parse_qs(scope.get("query_string", b"").decode()).get("token") or [None])[0]
        user = self.config.check(token) if token else None
        if user is not None:
            scope.setdefault("state", {})["user"] = user
            await self.app(scope, receive, send)
            return
        if kind == "websocket":
            await receive()  # websocket.connect
            await send({"type": "websocket.close", "code": 1008, "reason": "Sign in required"})
            return
        body = b'{"detail":"Sign in required"}'
        await send(
            {
                "type": "http.response.start",
                "status": 401,
                "headers": [
                    (b"content-type", b"application/json"),
                    (b"content-length", str(len(body)).encode()),
                    (b"www-authenticate", b"Bearer"),
                ],
            }
        )
        await send({"type": "http.response.body", "body": body})


class LoginRequest(BaseModel):
    username: str = Field(min_length=1, max_length=120)
    password: str = Field(min_length=1, max_length=512)


class LoginResponse(BaseModel):
    token: str
    username: str
    expires_at: int = Field(description="Unix time (s) when the token stops working")


class AuthStatus(BaseModel):
    enabled: bool = Field(description="False when no account is configured (development)")
    username: str | None = Field(
        default=None, description="Set when the request carries a valid token"
    )


def build_router(config: AuthConfig | None, limiter: RateLimiter) -> APIRouter:
    router = APIRouter(prefix="/auth", tags=["auth"])

    @router.get("/status", response_model=AuthStatus)
    async def auth_status(request: Request) -> AuthStatus:
        if config is None:
            return AuthStatus(enabled=False)
        tok = _bearer(request.scope.get("headers", []))
        return AuthStatus(enabled=True, username=config.check(tok) if tok else None)

    @router.post("/login", response_model=LoginResponse)
    async def login(req: LoginRequest, request: Request) -> LoginResponse:
        if config is None:
            raise HTTPException(status_code=404, detail="Sign-in is not enabled on this server")
        ip = request.client.host if request.client else "unknown"
        # Only failed attempts count, so a legitimate user is never locked out by signing in.
        if limiter.exhausted(ip):
            raise HTTPException(
                status_code=429, detail="Too many sign-in attempts; wait a minute and try again."
            )
        user_ok = hmac.compare_digest(req.username.encode(), config.user.encode())
        pw_ok = verify_password(req.password, config.password_hash)  # always run: same timing
        if not (user_ok and pw_ok):
            limiter.record(ip)
            log.info("sign-in failed from %s", ip)
            raise HTTPException(status_code=401, detail="Invalid username or password")
        token, exp = config.issue()
        return LoginResponse(token=token, username=config.user, expires_at=exp)

    return router
