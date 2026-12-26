import hashlib
import re
from collections import OrderedDict
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from threading import RLock
from time import monotonic
from typing import NamedTuple
from uuid import UUID

import jwt
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.rsa import RSAPrivateKey
from requests import PreparedRequest
from requests.auth import AuthBase

_KEY_ID_PATTERN = re.compile(r"[A-Za-z0-9._-]{1,64}")


_PRIVATE_KEY_CACHE_MAXSIZE = 128
_PRIVATE_KEY_CACHE_TTL_SECONDS = 15 * 60


class _PrivateKeyCacheInfo(NamedTuple):
    hits: int
    misses: int
    maxsize: int
    currsize: int


class _PrivateKeyCache:
    def __init__(self) -> None:
        self._entries: OrderedDict[bytes, tuple[float, RSAPrivateKey]] = OrderedDict()
        self._lock = RLock()
        self._hits = 0
        self._misses = 0

    def load(self, pem: str, passphrase: str) -> RSAPrivateKey:
        cache_key = hashlib.sha256(
            pem.encode("utf-8") + b"\0" + passphrase.encode("utf-8")
        ).digest()
        with self._lock:
            now = monotonic()
            while self._entries:
                oldest_key, (expires_at, _) = next(iter(self._entries.items()))
                if expires_at > now:
                    break
                del self._entries[oldest_key]

            cached = self._entries.get(cache_key)
            if cached is not None:
                self._hits += 1
                return cached[1]

            self._misses += 1
            key = serialization.load_pem_private_key(
                pem.encode("utf-8"),
                passphrase.encode("utf-8"),
            )
            if not isinstance(key, RSAPrivateKey):
                raise TypeError("credentials must use an RSA private key")

            self._entries[cache_key] = (now + _PRIVATE_KEY_CACHE_TTL_SECONDS, key)
            while len(self._entries) > _PRIVATE_KEY_CACHE_MAXSIZE:
                self._entries.popitem(last=False)
            return key

    def cache_clear(self) -> None:
        with self._lock:
            self._entries.clear()
            self._hits = 0
            self._misses = 0

    def cache_info(self) -> tuple[int, int, int, int]:
        with self._lock:
            return _PrivateKeyCacheInfo(
                self._hits,
                self._misses,
                _PRIVATE_KEY_CACHE_MAXSIZE,
                len(self._entries),
            )


_PRIVATE_KEY_CACHE = _PrivateKeyCache()


def _load_private_key(pem: str, passphrase: str) -> RSAPrivateKey:
    return _PRIVATE_KEY_CACHE.load(pem, passphrase)


def _load_private_key_bytes(pem: bytes, password: bytes) -> RSAPrivateKey:
    return _load_private_key(pem.decode("utf-8"), password.decode("utf-8"))


@dataclass
class JWTAuth(AuthBase):
    project_id: UUID
    kid: UUID
    private_key: str
    private_key_password: str | None = None
    token: str = field(init=False)
    expiration_time: datetime = field(init=False)

    def __post_init__(self) -> None:
        self.expiration_time = self.get_expiration_time()
        self.token = self.create_jwt()

    def create_jwt(self) -> str:
        """Create a new JWT token."""
        key = (
            _load_private_key(self.private_key, self.private_key_password)
            if self.private_key_password
            else self.private_key
        )
        return jwt.encode(
            payload={
                "iat": datetime.now(tz=UTC),
                "exp": self.expiration_time,
                "iss": str(self.project_id),
            },
            key=key,
            algorithm="RS256",
            headers={"kid": str(self.kid)},
        )

    def get_expiration_time(self) -> datetime:
        """Get the expiration time of the current token."""
        return datetime.now(tz=UTC) + timedelta(minutes=5)

    def renew_token(self) -> None:
        """Renew the JWT token if it has expired."""
        if datetime.now(tz=UTC) >= self.expiration_time:
            self.token = self.create_jwt()
            self.expiration_time = self.get_expiration_time()

    def update_credentials(self, project_id: UUID, kid: UUID) -> None:
        """Update project_id and kid, and renew the token."""
        self.project_id = project_id
        self.kid = kid
        self.expiration_time = self.get_expiration_time()  # Reset expiration time
        self.token = self.create_jwt()  # Regenerate the token

    def __call__(self, r: PreparedRequest) -> PreparedRequest:
        """Attach the JWT token to the request."""
        self.renew_token()  # Check and renew the token if necessary
        r.headers["Authorization"] = f"Bearer {self.token}"
        return r


@dataclass
class TrustedSystemAuth(AuthBase):
    private_key: str
    private_key_password: str | None = None
    kid: str = field(kw_only=True)
    token: str = field(init=False)
    expiration_time: datetime = field(init=False)

    def __post_init__(self) -> None:
        if _KEY_ID_PATTERN.fullmatch(self.kid) is None:
            raise ValueError("trusted-system key ID must be 1..64 safe characters")
        self.expiration_time = self.get_expiration_time()
        self.token = self.create_jwt()

    def create_jwt(self, expiration_time: datetime | None = None) -> str:
        """Create a JWT for trusted-system endpoints."""
        key: str | RSAPrivateKey = self.private_key
        if self.private_key_password:
            key = _load_private_key_bytes(
                self.private_key.encode("utf-8"),
                password=self.private_key_password.encode("utf-8"),
            )
        return jwt.encode(
            payload={
                "iat": datetime.now(tz=UTC),
                "exp": expiration_time or self.expiration_time,
                "iss": "system",
            },
            key=key,
            algorithm="RS256",
            headers={"kid": self.kid},
        )

    def get_expiration_time(self) -> datetime:
        """Get the expiration time of the current token."""
        return datetime.now(tz=UTC) + timedelta(minutes=5)

    def renew_token(self) -> None:
        """Renew the JWT token if it has expired."""
        if datetime.now(tz=UTC) >= self.expiration_time:
            expiration_time = self.get_expiration_time()
            token = self.create_jwt(expiration_time)
            self.expiration_time = expiration_time
            self.token = token

    def __call__(self, r: PreparedRequest) -> PreparedRequest:
        """Attach the trusted-system JWT token to the request."""
        self.renew_token()
        r.headers["Authorization"] = f"Bearer {self.token}"
        return r
