from pathlib import Path
from unittest.mock import Mock
from uuid import uuid4

import jwt
import pytest
import requests
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from realerikrani.baseclient import BaseClient

from realerikrani.projectclient import (
    Project,
    ProjectClient,
    TrustedSystemAuth,
    cli_config,
)


@pytest.fixture
def auth() -> TrustedSystemAuth:
    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    private_pem = private_key.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption(),
    ).decode()
    return TrustedSystemAuth(private_pem, kid="trusted-system-test")


def test_trusted_system_auth_uses_system_issuer(auth: TrustedSystemAuth) -> None:
    public_key = serialization.load_pem_private_key(
        auth.private_key.encode(), password=None
    ).public_key()
    decoded = jwt.decode(auth.token, public_key, algorithms=["RS256"])
    assert decoded["iss"] == "system"
    assert jwt.get_unverified_header(auth.token)["kid"] == "trusted-system-test"

    request = auth(requests.Request("GET", "https://api.example.test").prepare())
    assert request.headers["Authorization"] == f"Bearer {auth.token}"


def test_trusted_system_auth_rejects_invalid_key_id() -> None:
    with pytest.raises(ValueError, match="trusted-system key ID"):
        TrustedSystemAuth("", kid="invalid/key-id")


def test_trusted_system_cli_loads_configured_private_key(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    private_pem = private_key.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption(),
    ).decode()
    public_key = private_key.public_key()
    config_path = tmp_path / "project.ini"
    config_path.write_text(
        "[DEFAULT]\nurl = https://api.example.test\n"
        "[TRUSTED_SYSTEM]\n"
        "kid = trusted-system-test\n"
        f"private = {tmp_path / 'system-private.pem'}\n",
        encoding="utf-8",
    )
    (tmp_path / "system-private.pem").write_text(private_pem, encoding="utf-8")
    monkeypatch.setenv("PROJECT_CLI_CONFIG_PATH", str(config_path))

    client = cli_config.create_trusted_system_project_client()

    assert isinstance(client.trusted_system_auth, TrustedSystemAuth)
    claims = jwt.decode(
        client.trusted_system_auth.token, public_key, algorithms=["RS256"]
    )
    assert claims["iss"] == "system"
    assert jwt.get_unverified_header(client.trusted_system_auth.token)["kid"] == (
        "trusted-system-test"
    )


def test_read_projects_in_group_uses_system_auth(auth: TrustedSystemAuth) -> None:
    group_id = uuid4()
    cursor = str(uuid4())
    http_client = Mock(spec=BaseClient)
    http_client.url = "https://api.example.test"
    project_data = {
        "id": str(uuid4()),
        "name": "example",
        "created_at_us": 1_798_900_000_000_000,
    }
    http_client.get.return_value.json.return_value = {
        "projects": [project_data],
        "next_page_token": cursor,
    }
    client = ProjectClient(http_client, trusted_system_auth=auth)

    projects, token = client.read_projects_in_group(group_id, page_size=10)

    assert projects == [Project.make(project_data)]
    assert token == cursor
    http_client.get.assert_called_once_with(
        "https://api.example.test/system/projects",
        auth=auth,
        params={"group_id": str(group_id), "page_size": 10},
    )


@pytest.mark.parametrize(
    ("page_size", "page_token"),
    [(None, None), (1, "token")],
)
def test_read_projects_in_group_requires_one_pagination_parameter(
    auth: TrustedSystemAuth, page_size: int | None, page_token: str | None
) -> None:
    client = ProjectClient(Mock(spec=BaseClient), trusted_system_auth=auth)

    with pytest.raises(ValueError, match="provide either page_size or page_token"):
        client.read_projects_in_group(uuid4(), page_size, page_token)


def test_group_membership_mutations_use_system_auth(auth: TrustedSystemAuth) -> None:
    project_id = uuid4()
    group_id = uuid4()
    http_client = Mock(spec=BaseClient)
    http_client.url = "https://api.example.test"
    client = ProjectClient(http_client, trusted_system_auth=auth)

    client.add_project_to_group(project_id, group_id)
    client.delete_project_from_group(project_id, group_id)

    url = f"https://api.example.test/system/projects/{project_id}/groups/{group_id}"
    http_client.post.assert_called_once_with(url, data={}, auth=auth)
    http_client.delete.assert_called_once_with(url, auth=auth)


def test_trusted_system_operations_require_trusted_auth() -> None:
    client = ProjectClient(Mock(spec=BaseClient))

    with pytest.raises(ValueError, match="trusted-system credentials are required"):
        client.add_project_to_group(uuid4(), uuid4())


def test_read_projects_in_group_uses_page_token(auth: TrustedSystemAuth) -> None:
    group_id = uuid4()
    cursor = str(uuid4())
    http_client = Mock(spec=BaseClient)
    http_client.url = "https://api.example.test"
    http_client.get.return_value.json.return_value = {
        "projects": [],
        "next_page_token": None,
    }
    client = ProjectClient(http_client, trusted_system_auth=auth)

    client.read_projects_in_group(group_id, page_token=cursor)

    http_client.get.assert_called_once_with(
        "https://api.example.test/system/projects",
        auth=auth,
        params={"group_id": str(group_id), "page_token": cursor},
    )
