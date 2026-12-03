"""Start the public Compose stack in an isolated Docker project."""

import os
import secrets
import subprocess
from pathlib import Path
from shutil import copyfile, copytree
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]


def smoke(directory: Path) -> None:
    project = f"turnix-release-smoke-{secrets.token_hex(5)}"
    root, migration, admin, login, publisher = (secrets.token_hex(24) for _ in range(5))
    runtime = secrets.token_hex(24) + "$# with spaces"
    env = {
        key: value
        for key, value in os.environ.items()
        if not key.startswith(("TURNIX_", "COMPOSE_"))
    }
    copyfile(ROOT / "compose.yaml", directory / "compose.yaml")
    copytree(ROOT / "bootstrap", directory / "bootstrap")
    copyfile(ROOT / "versions.env.example", directory / "versions.env")

    def configure(name: str, **values: str) -> None:
        (directory / name).write_text(
            "".join(f"{key}={value}\n" for key, value in values.items()), encoding="utf-8"
        )

    configure(".env", TURNIX_PUBLISHED_PORT="0", TURNIX_ADMIN_PUBLISHED_PORT="0")
    configure(".env.mariadb", MARIADB_DATABASE="turnix", MARIADB_ROOT_PASSWORD=root)
    configure(
        ".env.turnix",
        TURNIX_DB_HOST="db",
        TURNIX_DB_NAME="turnix",
        TURNIX_DB_USER="turnix",
        TURNIX_DB_PASSWORD=f"'{runtime}'",
        TURNIX_AUTO_INGEST="false",
    )
    configure(
        ".env.turnix-migrate",
        TURNIX_DB_HOST="db",
        TURNIX_DB_NAME="turnix",
        TURNIX_MIGRATION_DB_USER="turnix_migrator",
        TURNIX_MIGRATION_DB_PASSWORD=migration,
    )
    configure(
        ".env.turnix-admin",
        TURNIX_ADMIN_DB_HOST="db",
        TURNIX_ADMIN_DB_NAME="turnix",
        TURNIX_ADMIN_DB_USER="turnix_admin",
        TURNIX_ADMIN_DB_PASSWORD=admin,
        TURNIX_ADMIN_HOST="0.0.0.0",
        TURNIX_ADMIN_SECURE_COOKIE="true",
        TURNIX_ADMIN_USERNAME="admin",
        TURNIX_ADMIN_PASSWORD=login,
    )
    configure(
        ".env.turnix-publisher",
        TURNIX_DB_HOST="db",
        TURNIX_DB_NAME="turnix",
        TURNIX_DB_USER="turnix_publisher_reader",
        TURNIX_DB_PASSWORD=publisher,
    )

    def compose(*args: str, required: bool = True) -> None:
        subprocess.run(
            [
                "docker",
                "compose",
                "--project-name",
                project,
                "--env-file",
                ".env",
                "--env-file",
                "versions.env",
                *args,
            ],
            cwd=directory,
            env=env,
            text=True,
            check=required,
        )

    try:
        compose("pull", "db", "turnix", "turnix-admin")
        compose("up", "-d", "--wait", "--wait-timeout", "180")
        compose("--profile", "boe-publisher", "run", "--rm", "turnix-publisher-db-provision")
        compose("run", "--rm", "--no-deps", "turnix-db-provision")
        compose("run", "--rm", "--no-deps", "turnix-admin-db-provision")
        for service, port in (("turnix", 8000), ("turnix-admin", 8010)):
            compose(
                "exec",
                "-T",
                service,
                "/app/.venv/bin/python",
                "-c",
                "import json, sys, urllib.request; "
                "response = urllib.request.urlopen(sys.argv[1], timeout=5); "
                "assert json.load(response) == {'status': 'ok'}",
                f"http://127.0.0.1:{port}/health/ready",
            )
    finally:
        compose("--profile", "boe-publisher", "down", "--volumes", "--remove-orphans", required=False)


if __name__ == "__main__":
    with TemporaryDirectory(prefix="turnix-compose-release-") as directory:
        smoke(Path(directory))
