"""Local API pairing, bearer-token authentication, origin validation, and rate limiting."""

from __future__ import annotations

import contextlib
import os
import re
import secrets
import threading
import time
from collections import deque
from typing import TYPE_CHECKING

from fastapi import Header, HTTPException, Request, status

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable
    from pathlib import Path

CHROME_EXTENSION_ID_RE = re.compile(r"^[a-p]{32}$")
CHROME_EXTENSION_ORIGIN_RE = re.compile(r"^chrome-extension://([a-p]{32})$")


class TokenAndPairingManager:
    """Manages local API bearer token persistence and explicit extension pairing codes."""

    def __init__(
        self,
        *,
        token_path: Path,
        initial_token: str | None = None,
        allowed_extension_ids: tuple[str, ...] = (),
        allowed_local_origins: tuple[str, ...] = (),
        initial_pairing_code: str | None = None,
    ) -> None:
        self._token_path = token_path
        self._allowed_extension_ids = set(allowed_extension_ids)
        self._allowed_local_origins = set(allowed_local_origins)
        self._paired_extension_ids: set[str] = set()
        self._lock = threading.Lock()
        self._token = initial_token or self._load_or_create_token(token_path)
        self._pairing_code = initial_pairing_code or self._generate_pairing_code()

    @property
    def pairing_code(self) -> str:
        """Current short pairing code displayed to the user in the desktop app."""
        with self._lock:
            return self._pairing_code

    @property
    def token(self) -> str:
        with self._lock:
            return self._token

    @property
    def paired_extension_ids(self) -> tuple[str, ...]:
        with self._lock:
            return tuple(sorted(self._paired_extension_ids))

    def rotate_pairing_code(self) -> str:
        """Generate a fresh pairing code."""
        with self._lock:
            self._pairing_code = self._generate_pairing_code()
            return self._pairing_code

    def pair_extension(self, *, extension_id: str, pairing_code: str) -> str:
        """Validate extension ID and pairing code, returning the API bearer token."""
        if not CHROME_EXTENSION_ID_RE.match(extension_id):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Invalid Chrome extension identifier.",
            )
        if self._allowed_extension_ids and extension_id not in self._allowed_extension_ids:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Extension ID is not in the configured allowlist.",
            )

        with self._lock:
            if not secrets.compare_digest(pairing_code.strip().upper(), self._pairing_code.upper()):
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Invalid pairing code.",
                )
            self._paired_extension_ids.add(extension_id)
            return self._token

    def verify_bearer(self, authorization: str | None) -> None:
        """Verify Authorization: Bearer <token> header using constant-time comparison."""
        if not authorization or not authorization.startswith("Bearer "):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Missing or malformed Bearer authorization header.",
            )
        candidate = authorization[len("Bearer ") :].strip()
        with self._lock:
            valid = secrets.compare_digest(candidate, self._token)
        if not valid:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid API authentication token.",
            )

    def validate_origin(self, origin: str | None) -> None:
        """Reject requests coming from arbitrary web pages (http/https/null origins)."""
        if origin is None:
            return
        if origin in self._allowed_local_origins:
            return
        match = CHROME_EXTENSION_ORIGIN_RE.match(origin)
        if match is None:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Origin is not an authorized Chrome extension.",
            )
        ext_id = match.group(1)
        if self._allowed_extension_ids and ext_id not in self._allowed_extension_ids:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Extension origin is not allowlisted.",
            )

    @staticmethod
    def _generate_pairing_code() -> str:
        alphabet = "23456789ABCDEFGHJKLMNPQRSTUVWXYZ"
        return "".join(secrets.choice(alphabet) for _ in range(6))

    @staticmethod
    def _load_or_create_token(path: Path) -> str:
        path.parent.mkdir(parents=True, exist_ok=True)
        if path.exists():
            existing = path.read_text(encoding="utf-8").strip()
            if len(existing) >= 32:
                return existing
        token = secrets.token_urlsafe(32)
        path.write_text(token, encoding="utf-8")
        with contextlib.suppress(OSError):
            os.chmod(path, 0o600)
        return token


class SlidingWindowRateLimiter:
    """In-memory per-minute rate limiter for local API protection."""

    def __init__(self, max_requests_per_minute: int = 600) -> None:
        self._max_requests = max(1, max_requests_per_minute)
        self._timestamps: deque[float] = deque()
        self._lock = threading.Lock()

    def check(self) -> None:
        now = time.monotonic()
        cutoff = now - 60.0
        with self._lock:
            while self._timestamps and self._timestamps[0] < cutoff:
                self._timestamps.popleft()
            if len(self._timestamps) >= self._max_requests:
                raise HTTPException(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    detail="Rate limit exceeded.",
                )
            self._timestamps.append(now)


def make_auth_dependency(
    auth_manager: TokenAndPairingManager,
    rate_limiter: SlidingWindowRateLimiter,
) -> Callable[[Request, str | None, str | None], Awaitable[None]]:
    """Build FastAPI dependency enforcing origin, rate limit, and bearer auth."""

    async def verify_request(
        request: Request,
        authorization: str | None = Header(default=None),
        origin: str | None = Header(default=None),
    ) -> None:
        _ = request
        rate_limiter.check()
        auth_manager.validate_origin(origin)
        auth_manager.verify_bearer(authorization)

    return verify_request
