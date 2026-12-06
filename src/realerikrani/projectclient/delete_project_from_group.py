import argparse
from uuid import UUID

from . import config


def run(args: argparse.Namespace) -> None:
    config.create_trusted_system_project_client().delete_project_from_group(
        args.project_id, args.group_id
    )
    print(f"Removed project {args.project_id} from group {args.group_id}")


def add_parser(subparsers: argparse._SubParsersAction) -> None:
    parser = subparsers.add_parser(
        "system-project-group-delete", help="Remove a project from a group."
    )
    parser.add_argument("project_id", type=UUID, help="The project id")
    parser.add_argument("group_id", type=UUID, help="The group id")
    parser.set_defaults(func=run)
