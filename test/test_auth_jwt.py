from unittest.mock import Mock
from uuid import uuid4

import jwt
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa

from realerikrani.projectclient import JWTAuth, TrustedSystemAuth
from realerikrani.projectclient.auth_jwt import _load_private_key, _PrivateKeyCache


def test_project_jwt_uses_cached_key_and_has_valid_claims(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    project_id = uuid4()
    password = b"test-passphrase"
    private_pem = private_key.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.BestAvailableEncryption(password),
    ).decode()

    load_key = Mock(wraps=serialization.load_pem_private_key)
    monkeypatch.setattr(serialization, "load_pem_private_key", load_key)
    auth = JWTAuth(project_id, uuid4(), private_pem, password.decode())
    JWTAuth(project_id, uuid4(), private_pem, password.decode())

    claims = jwt.decode(auth.token, private_key.public_key(), algorithms=["RS256"])
    assert claims["iss"] == str(project_id)
    load_key.assert_called_once()


def test_project_jwt_cache_distinguishes_replaced_keys() -> None:
    test_passphrase = "test-passphrase"  # noqa: S105
    private_pem_1 = (
        rsa.generate_private_key(public_exponent=65537, key_size=2048)
        .private_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PrivateFormat.PKCS8,
            encryption_algorithm=serialization.BestAvailableEncryption(
                test_passphrase.encode()
            ),
        )
        .decode()
    )
    private_pem_2 = (
        rsa.generate_private_key(public_exponent=65537, key_size=2048)
        .private_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PrivateFormat.PKCS8,
            encryption_algorithm=serialization.BestAvailableEncryption(
                test_passphrase.encode()
            ),
        )
        .decode()
    )

    first_key = _load_private_key(private_pem_1, test_passphrase)
    assert _load_private_key(private_pem_1, test_passphrase) is first_key
    assert _load_private_key(private_pem_2, test_passphrase) is not first_key


def test_project_private_key_cache_expires_after_ttl(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    test_passphrase = "test-passphrase"  # noqa: S105
    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    private_pem = private_key.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.BestAvailableEncryption(
            test_passphrase.encode()
        ),
    ).decode()
    current_time = [100.0]
    ttl_seconds = 15 * 60
    monkeypatch.setattr(
        "realerikrani.projectclient.auth_jwt.monotonic", lambda: current_time[0]
    )
    cache = _PrivateKeyCache()
    first_key = cache.load(private_pem, test_passphrase)
    current_time[0] += ttl_seconds - 1
    assert cache.load(private_pem, test_passphrase) is first_key
    current_time[0] += 1
    second_key = cache.load(private_pem, test_passphrase)

    assert second_key is not first_key


def test_trusted_system_auth_uses_shared_encrypted_key_cache(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    password = b"trusted-system-passphrase"
    private_pem = private_key.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.BestAvailableEncryption(password),
    ).decode()
    key_id = "trusted-system-test"

    load_key = Mock(wraps=serialization.load_pem_private_key)
    monkeypatch.setattr(serialization, "load_pem_private_key", load_key)
    project_auth = JWTAuth(uuid4(), uuid4(), private_pem, password.decode())
    trusted_auth = TrustedSystemAuth(private_pem, password.decode(), kid=key_id)

    project_claims = jwt.decode(
        project_auth.token, private_key.public_key(), algorithms=["RS256"]
    )
    trusted_claims = jwt.decode(
        trusted_auth.token, private_key.public_key(), algorithms=["RS256"]
    )
    assert project_claims["iss"] != "system"
    assert trusted_claims["iss"] == "system"
    assert jwt.get_unverified_header(trusted_auth.token)["kid"] == key_id
    load_key.assert_called_once()
