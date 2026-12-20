import re
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from uuid import UUID

import jwt
from cryptography.hazmat.primitives import serialization
from requests import PreparedRequest
from requests.auth import AuthBase

_KEY_ID_PATTERN = re.compile(r"[A-Za-z0-9._-]{1,64}")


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
        key = self.private_key
        if self.private_key_password:
            pem_bytes = key.encode("utf-8")
            pass_bytes = self.private_key_password.encode("utf-8")
            key = serialization.load_pem_private_key(  # type: ignore[assignment]
                pem_bytes,
                password=pass_bytes,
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
        key = self.private_key
        if self.private_key_password:
            key = serialization.load_pem_private_key(  # type: ignore[assignment]
                key.encode("utf-8"),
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
