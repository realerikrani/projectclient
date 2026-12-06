import argparse
from uuid import UUID

from . import config


def run(args: argparse.Namespace) -> None:
    client = config.create_trusted_system_project_client()
    if args.parameter == "page_size":
        projects, token = client.read_projects_in_group(
            args.group_id, page_size=int(args.value)
        )
    else:
        projects, token = client.read_projects_in_group(
            args.group_id, page_token=args.value
        )
    print(str(projects) + f"; next page token: {token}")


def add_parser(subparsers: argparse._SubParsersAction) -> None:
    parser = subparsers.add_parser(
        "system-projects-read", help="Read projects belonging to a group."
    )
    parser.add_argument("group_id", type=UUID, help="The group id")
    parser.add_argument(
        "parameter",
        choices=["page_size", "page_token"],
        help="The pagination parameter",
    )
    parser.add_argument("value", help="The pagination parameter value")
    parser.set_defaults(func=run)
