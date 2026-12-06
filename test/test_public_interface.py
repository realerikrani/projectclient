from realerikrani.projectclient import *


def test_it_exports_auth():
    assert JWTAuth
    assert TrustedSystemAuth


def test_it_exports_client():
    assert ProjectClient
    assert Key
    assert Project


def test_it_exports_cli():
    assert cli_config
    assert cli_create_new_key
    assert cli_create_project_with_key
    assert cli_delete_key
    assert cli_delete_project
    assert cli_read_project
    assert cli_read_keys
    assert cli_read_group_projects
    assert cli_add_project_to_group
    assert cli_delete_project_from_group
