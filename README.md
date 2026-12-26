# projectclient

API client and CLI for <https://github.com/realerikrani/project>.

## CLI

Pip-install projectclient.

Set `export PROJECT_CLI_CONFIG_PATH=/path/to/config.ini`

which contains the URL of your project API

```
[DEFAULT]
url = http://localhost:5000
```

Then can call the

```bash
cli_project -h
usage: cli_project [-h] {create,read,delete,key-create,keys-read,key-delete,system-projects-read,system-project-group-add,system-project-group-delete} ...

CLI for managing projects and keys.

positional arguments:
  {create,read,delete,key-create,keys-read,key-delete}
    create              Create a project with a key.
    read                Read a project.
    delete              Delete a project.
    key-create          Create a new key for a project.
    keys-read           Read public keys of a project.
    key-delete          Delete a key.
    system-projects-read
                        Read projects belonging to a group.
    system-project-group-add
                        Add a project to a group.
    system-project-group-delete
                        Remove a project from a group.

options:
  -h, --help            show this help message and exit
```

After creating a project, the ini-file shall be updated by the code.
For example, it could be similar to

```
[DEFAULT]
url = http://localhost:5000
current_key_id = 01744bc7-45e5-4a49-837b-3677e6cc65f7
current_project_id = 3c6955c4-2ag9-4f31-ba75-9e96afca5ee4

[01744bc7-45e5-4a49-837b-3677e6cc65f7@3c6955c4-2ag9-4f31-ba75-9e96afca5ee4]
public = /Users/john/Documents/demo/pubkey.pem
private = /Users/john/Documents/demo/key.pem.enc
```

### Trusted-system endpoints

The trusted-system commands require a separate RSA private key whose matching
public key is configured in the API server's `system-keyring`. The server must
be registered with `register_project_with_trusted_system_endpoints`. Do not use
a project's management key for these operations.

Add the private key file path to the CLI config:

```
[TRUSTED_SYSTEM]
kid = trusted-system-2026
private = /path/to/trusted-system-private-key.pem
```

The `kid` must exactly match a key ID in the receiver's keyring. It is included
in every trusted-system JWT so the receiver selects the corresponding public
key.

Keep this private key protected and outside source control. If it is encrypted,
the CLI prompts for its passphrase when a trusted-system command runs.

The CLI commands are:

```bash
cli_project system-projects-read GROUP_ID page_size 50
cli_project system-projects-read GROUP_ID page_token NEXT_PAGE_TOKEN
cli_project system-project-group-add PROJECT_ID GROUP_ID
cli_project system-project-group-delete PROJECT_ID GROUP_ID
```

The first projects-read request takes a `page_size`; subsequent requests use
the returned next-page token. The system JWT is signed with the configured
private key and carries issuer `system`.
The JWT header also carries the configured `kid`.

## API Client

Encrypted RSA private keys used by `JWTAuth` and `TrustedSystemAuth` are parsed
through a bounded, process-local cache. See the
[architecture note](architecture.md#encrypted-private-key-cache) for why it is
needed, how its expiry and size limits work, and why it uses a custom cache
rather than `functools.lru_cache`.

```py
from realerikrani.projectclient import JWTAuth, ProjectClient
from realerikrani.baseclient import BaseAdapter, BaseClient


def create_project_client() -> ProjectClient:
    adapter = BaseAdapter()
    with requests.Session() as session:
        jwt_auth = None
        with suppress(KeyError):
            jwt_auth = JWTAuth(
                YOUR_CONF[YOUR_PROJECT_ID], 
                YOUR_CONF[YOUR_KEY_ID], 
                YOUR_CONF[YOUR_PRIVATE_KEY_ENCRYPTED_PEM_STRING], 
                YOUR_CONF[YOUR_PRIVATE_KEY_ENCRYPTED_PEM_PASSPHRASE]
            )
            # If you don't have encrypted key, then don't provide the passphrase
            # jwt_auth = JWTAuth(YOUR_CONF[YOUR_PROJECT_ID], YOUR_CONF[YOUR_KEY_ID], YOUR_CONF[YOUR_PRIVATE_KEY_PEM_STR])
        baseclient = BaseClient(
            session=session, adapter=adapter, url=read_url(config), auth=jwt_auth
        )
        return ProjectClient(baseclient)
```

For trusted-system API calls, pass a `TrustedSystemAuth` created from the
matching private key. It signs short-lived JWTs with issuer `system`:

```py
import requests
from realerikrani.baseclient import BaseAdapter, BaseClient
from realerikrani.projectclient import ProjectClient, TrustedSystemAuth

session = requests.Session()
baseclient = BaseClient(
    session=session,
    adapter=BaseAdapter(),
    url=API_URL,
)
project_client = ProjectClient(
    baseclient,
    trusted_system_auth=TrustedSystemAuth(
        TRUSTED_SYSTEM_PRIVATE_KEY_PEM, kid="trusted-system-2026"
    ),
)

projects, next_page_token = project_client.read_projects_in_group(
    GROUP_ID, page_size=50
)
project_client.add_project_to_group(PROJECT_ID, GROUP_ID)
project_client.delete_project_from_group(PROJECT_ID, GROUP_ID)
```

For an encrypted PEM, provide its passphrase as the second argument:
`TrustedSystemAuth(TRUSTED_SYSTEM_PRIVATE_KEY_PEM, PRIVATE_KEY_PASSPHRASE, kid="trusted-system-2026")`.

For planned key rotation, first add the replacement public key under a new ID
to the receiver's `system-keyring` and reload the receiver. Then update the
signer's private-key file and `kid` together, verify trusted-system requests,
and remove the old key from the receiver ring. If a key is suspected
compromised, an authorized deployment operator must coordinate replacing the
signer credential and receiver trust configuration; do not authorize that
replacement with the compromised key.

## Direct Dependencies:

- requests - licensed under the Apache License 2.0
- realerikrani-baseclient - licensed under the Apache License 2.0
- pyjwt[crypto] - licensed under the MIT License