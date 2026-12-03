"""Provision the database identities required by the Compose services."""

import os
import sys
from pathlib import Path

import pymysql

SOCKET = "/run/mysqld/mysqld.sock"
DML = "SELECT, INSERT, UPDATE, DELETE"
DDL = "CREATE, ALTER, INDEX, CREATE VIEW, DROP"
ADMIN_GRANTS = {
    "api_tokens": (
        "SELECT (id, label, role, created_at_utc, revoked_at_utc, latest_request_utc), "
        "INSERT (label, role, created_at_utc, token_sha256), UPDATE (revoked_at_utc)"
    ),
    "boe_update_failures": "SELECT, UPDATE (resolved_at_utc, resolution_note)",
    "turnix_schema": "SELECT",
    "turnix_operations": "SELECT",
}


def setting(name: str) -> str:
    value = os.environ.get(name)
    if not value:
        raise ValueError(f"Set {name}.")
    return value


def password(name: str) -> str:
    filename = os.environ.get(f"{name}_FILE")
    if filename:
        if os.environ.get(name):
            raise ValueError(f"Set only one of {name} and {name}_FILE.")
        try:
            value = Path(filename).read_text(encoding="utf-8").rstrip("\r\n")
        except OSError:
            raise ValueError(f"Could not read {name}_FILE.") from None
        if value:
            return value
        raise ValueError(f"{name}_FILE is empty.")
    return setting(name)


def provision(mode: str, socket: str = SOCKET) -> None:
    schema = setting("MARIADB_DATABASE")
    quoted_schema = schema.replace("`", "``")
    grant_schema = quoted_schema.replace("%", r"\%").replace("_", r"\_")
    database_setting = "TURNIX_ADMIN_DB_NAME" if mode == "admin" else "TURNIX_DB_NAME"
    if setting(database_setting) != schema:
        raise ValueError(f"{database_setting} must match MARIADB_DATABASE.")

    accounts = {
        "turnix": (
            ("TURNIX_DB", {"*": DML}),
            ("TURNIX_MIGRATION_DB", {"*": f"{DML}, {DDL}"}),
        ),
        "admin": (("TURNIX_ADMIN_DB", ADMIN_GRANTS),),
        "publisher": (("TURNIX_DB", {"*": "SELECT"}),),
    }
    identities = [
        (setting(f"{prefix}_USER"), password(f"{prefix}_PASSWORD"), grants)
        for prefix, grants in accounts[mode]
    ]
    if any(user.casefold() == "root" for user, _, _ in identities):
        raise ValueError("Configure dedicated database users for the services.")
    if len({user for user, _, _ in identities}) != len(identities):
        raise ValueError("Configure distinct runtime and migration users.")

    with pymysql.connect(
        unix_socket=socket, user="root", password=password("MARIADB_ROOT_PASSWORD"),
        charset="utf8mb4", autocommit=True,
    ) as connection, connection.cursor() as cursor:
        for user, secret, grants in identities:
            cursor.execute("CREATE USER IF NOT EXISTS %s@%s IDENTIFIED BY %s", (user, "%", secret))
            account = cursor.mogrify("%s@%s", (user, "%"))
            for table, privileges in grants.items():
                database = grant_schema if table == "*" else quoted_schema
                cursor.execute(f"GRANT {privileges} ON `{database}`.{table} TO {account}")


if __name__ == "__main__":
    mode = sys.argv[1]
    try:
        provision(mode)
    except ValueError as error:
        sys.exit(str(error))
    except pymysql.MySQLError as error:
        sys.exit(f"Could not provision {mode} database accounts (MariaDB error {error.args[0]}).")
    print(f"Provisioned {mode} database accounts.")
