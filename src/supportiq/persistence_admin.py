"""Run owner-only retention or scoped deletion on a local SupportIQ database."""

import argparse
import json
from datetime import UTC, datetime
from getpass import getpass
from uuid import UUID

from supportiq.persistence import RetentionRepository


def execute(args: argparse.Namespace, repository: RetentionRepository) -> dict:
    if args.action == "purge":
        observations, feedback = repository.purge(datetime.now(UTC))
        return {"observations_expired": observations, "feedback_expired": feedback}
    if args.action == "delete-observation":
        return {"deleted": repository.delete_observation(args.scope, args.observation)}
    if args.action == "delete-feedback":
        return {"deleted": repository.delete_feedback(args.scope, args.feedback)}
    repository.delete_scope(args.scope)
    return {"status": "complete"}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("database")
    parser.add_argument("--port", type=int, default=5432)
    commands = parser.add_subparsers(dest="action", required=True)
    commands.add_parser("purge")
    for action in ("delete-observation", "delete-feedback", "delete-scope"):
        command = commands.add_parser(action)
        command.add_argument("scope", type=UUID)
        command.add_argument("--confirm-delete", action="store_true", required=True)
        if action != "delete-scope":
            command.add_argument(action.removeprefix("delete-"), type=UUID)
    args = parser.parse_args()

    from supportiq.postgres import PostgresRetentionRepository, local_engine

    engine = local_engine(
        "supportiq_migrate",
        getpass("Migration role password: "),
        database=args.database,
        port=args.port,
    )
    try:
        result = execute(args, PostgresRetentionRepository(engine))
    except Exception:
        parser.exit(
            1, "Maintenance failed. Check the local database and migration status.\n"
        )
    finally:
        engine.dispose()
    print(json.dumps(result))


if __name__ == "__main__":
    main()
