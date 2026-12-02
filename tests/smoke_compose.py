import base64
import json
import os
import secrets
import subprocess
from pathlib import Path
from shutil import copyfile
from tempfile import TemporaryDirectory

import httpx

ROOT = Path(__file__).resolve().parents[1]
TURNIX_SOURCE = Path(os.getenv("TURNIX_SOURCE", ROOT.parent / "turnix")).resolve()
BOE_ID = "BOE-A-2026-20389"
SEED = """
import base64, json, sys
from datetime import date
from turnix.boe import BOE, Candidate, parse_publication
from turnix.config import Settings, today
from turnix.database import Database, Evidence
from defusedxml.ElementTree import fromstring
db = Database(Settings.from_environment().database_url, Settings.from_environment().migrations_dir)
for data in json.load(sys.stdin):
    identifier = data["id"]
    xml = base64.b64decode(data["xml"])
    info = fromstring(xml, forbid_dtd=True).find("metadatos")
    day = date.fromisoformat(info.findtext("fecha_publicacion"))
    candidate = Candidate(identifier, info.findtext("titulo"), day,
        f"{BOE}/diario_boe/txt.php?id={identifier}",
        f"{BOE}/diario_boe/xml.php?id={identifier}")
    publication = parse_publication(candidate, xml)
    db.save_scan(day, True, [Evidence(publication, xml)])
db.complete_sync(today())
print(db.create_token("Smoke test", "owner"))
"""

CREATE_TOKEN = """
from turnix.config import Settings
from turnix.database import Database
settings = Settings.from_environment()
db = Database(settings.database_url, settings.migrations_dir)
print(db.create_token("Restored instance", "owner"))
"""


def main() -> None:
    with TemporaryDirectory(prefix="turnix-compose-smoke-") as directory:
        smoke(Path(directory))


def smoke(directory: Path) -> None:
    project = f"turnix-smoke-{secrets.token_hex(5)}"
    version = f"0.0.0-{project}"
    image = f"ghcr.io/strigonix/turnix:{version}"
    root_password = secrets.token_hex(32)
    runtime_password = secrets.token_hex(32)
    migration_password = secrets.token_hex(32)
    env = {
        key: value
        for key, value in os.environ.items()
        if not key.startswith(("TURNIX_", "COMPOSE_"))
    }
    env.update(MYSQL_PWD=root_password, COMPOSE_MENU="false")

    def env_file(name: str, **values: str) -> None:
        (directory / name).write_text(
            "".join(f"{key}={value}\n" for key, value in values.items()),
            encoding="utf-8",
        )

    copyfile(ROOT / "compose.yaml", directory / "compose.yaml")
    env_file(
        ".env",
        TURNIX_PUBLISHED_PORT="0",
        TURNIX_MIGRATIONS_VOLUME=f"{project}_boe_migrations",
    )
    env_file("versions.env", TURNIX_VERSION=version, TURNIX_ADMIN_VERSION=version)
    env_file(
        ".env.mariadb",
        MARIADB_DATABASE="turnix",
        MARIADB_ROOT_PASSWORD=root_password,
        TZ="UTC",
    )
    database = {
        "TURNIX_DB_HOST": "db",
        "TURNIX_DB_PORT": "3306",
        "TURNIX_DB_NAME": "turnix",
    }
    env_file(
        ".env.turnix",
        **database,
        TURNIX_DB_USER="turnix",
        TURNIX_DB_PASSWORD=runtime_password,
        TURNIX_AUTO_INGEST="false",
    )
    env_file(
        ".env.turnix-migrate",
        **database,
        TURNIX_MIGRATION_DB_USER="turnix_migrator",
        TURNIX_MIGRATION_DB_PASSWORD=migration_password,
    )
    env_file(
        ".env.turnix-admin",
        TURNIX_ADMIN_DB_HOST="db",
        TURNIX_ADMIN_DB_PORT="3306",
        TURNIX_ADMIN_DB_NAME="turnix",
        TURNIX_ADMIN_DB_USER="turnix_admin",
        TURNIX_ADMIN_DB_PASSWORD=secrets.token_hex(32),
        TURNIX_ADMIN_USERNAME="admin",
        TURNIX_ADMIN_PASSWORD=secrets.token_hex(32),
        TURNIX_ADMIN_HOST="0.0.0.0",
        TURNIX_ADMIN_PORT="8010",
        TURNIX_ADMIN_SECURE_COOKIE="true",
    )
    compose_args = [
        "docker",
        "compose",
        "--env-file",
        ".env",
        "--env-file",
        "versions.env",
        "--project-name",
        project,
        "--file",
        "compose.yaml",
    ]

    def compose(
        *args: str,
        input_text: str | None = None,
        capture: bool = False,
    ) -> str:
        result = subprocess.run(
            [*compose_args, *args],
            cwd=directory,
            env=env,
            text=True,
            input=input_text,
            stdout=subprocess.PIPE if capture else subprocess.DEVNULL,
            check=True,
        )
        return result.stdout.strip() if capture else ""

    def check_prices(token: str) -> None:
        addr = compose("port", "turnix", "8000", capture=True)
        response = httpx.get(
            f"http://{addr}/api/v1/prices/current",
            params={"province_code": "47", "tax_use": "non_fuel_or_stationary_engine"},
            headers={"Authorization": f"Bearer {token}"},
        )
        assert response.status_code == 200, response.status_code
        prices = response.json()["prices"]
        assert prices[0]["source"]["boe_id"] == BOE_ID
        history = httpx.get(
            f"http://{addr}/api/v1/prices/history",
            params={
                "province_code": "47",
                "tax_use": "non_fuel_or_stationary_engine",
                "from_date": "2008-07-01",
                "to_date": "2008-07-31",
            },
            headers={"Authorization": f"Bearer {token}"},
        )
        assert history.status_code == 200, history.status_code
        assert [row["source"]["boe_id"] for row in history.json()["prices"]] == [
            "BOE-A-2008-11701",
            "BOE-A-2008-11701",
        ]
        fiscal = httpx.get(
            f"http://{addr}/api/v1/prices/history",
            params={
                "province_code": "47",
                "tax_use": "non_fuel_or_stationary_engine",
                "from_date": "2026-10-01",
                "to_date": "2026-10-01",
            },
            headers={"Authorization": f"Bearer {token}"},
        )
        assert fiscal.status_code == 200, fiscal.status_code
        assert fiscal.json()["prices"][0]["variable"]["gross"] == "0.066387739"

    grants = f"""
        CREATE USER 'turnix'@'%' IDENTIFIED BY '{runtime_password}';
        CREATE USER 'turnix_migrator'@'%' IDENTIFIED BY '{migration_password}';
        GRANT SELECT, INSERT, UPDATE, DELETE ON turnix.* TO 'turnix'@'%';
        GRANT SELECT, INSERT, UPDATE, DELETE, CREATE, ALTER, INDEX, CREATE VIEW, DROP
            ON turnix.* TO 'turnix_migrator'@'%';
    """

    def prepare_database_accounts() -> None:
        compose("up", "--wait", "--wait-timeout", "120", "db")
        compose(
            "exec",
            "-T",
            "-e",
            "MYSQL_PWD",
            "db",
            "mariadb",
            "-u",
            "root",
            input_text=grants,
        )

    try:
        subprocess.run(["docker", "build", "-t", image, str(TURNIX_SOURCE)], check=True)
        prepare_database_accounts()
        compose("up", "--wait", "--wait-timeout", "120", "turnix")
        fixtures = TURNIX_SOURCE / "tests" / "fixtures"
        data = [
            {"id": fixture.name}
            | {
                extension: base64.b64encode(
                    fixture.with_suffix(f".{extension}").read_bytes()
                ).decode()
                for extension in ("xml",)
            }
            for fixture in (
                fixtures / BOE_ID,
                fixtures / "historical" / "BOE-A-2008-11701",
            )
        ]
        token = compose(
            "exec",
            "-T",
            "turnix",
            "/app/.venv/bin/python",
            "-c",
            SEED,
            input_text=json.dumps(data),
            capture=True,
        )
        check_prices(token)
        compose("stop")
        compose("up", "--force-recreate", "--wait", "--wait-timeout", "120", "turnix")
        check_prices(token)
        archive = subprocess.run(
            [
                *compose_args,
                "exec",
                "-T",
                "turnix",
                "/app/.venv/bin/turnix",
                "export-migrations",
            ],
            cwd=directory,
            env=env,
            stdout=subprocess.PIPE,
            check=True,
        ).stdout
        compose("stop")
        compose("rm", "-f", "turnix", "turnix-migrate", "db")
        subprocess.run(
            [
                "docker",
                "volume",
                "rm",
                f"{project}_mariadb_data",
                f"{project}_boe_migrations",
            ],
            cwd=directory,
            env=env,
            stdout=subprocess.DEVNULL,
            check=True,
        )
        subprocess.run(
            [
                *compose_args,
                "run",
                "--rm",
                "--no-deps",
                "-T",
                "turnix",
                "import-migrations",
                "-",
                "--archive-dir",
                "/var/lib/turnix/migrations",
            ],
            cwd=directory,
            env=env,
            input=archive,
            check=True,
        )
        prepare_database_accounts()
        compose("up", "--force-recreate", "--wait", "--wait-timeout", "120", "turnix")
        restored_token = compose(
            "exec",
            "-T",
            "turnix",
            "/app/.venv/bin/python",
            "-c",
            CREATE_TOKEN,
            capture=True,
        )
        check_prices(restored_token)
        print(
            "Compose smoke check passed, including archive export and replay into a new DB."
        )
    finally:
        try:
            compose("down", "--volumes")
        finally:
            subprocess.run(["docker", "image", "rm", image], check=False)


if __name__ == "__main__":
    main()
