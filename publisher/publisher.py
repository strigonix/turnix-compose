"""Publish confirmed Turnix BOE migrations through a protected pull request."""

from __future__ import annotations

import base64
import json
import logging
import os
import subprocess
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import jwt

LOG = logging.getLogger("turnix_migration_publisher")
API_ROOT = "https://api.github.com"
BRANCH = "migrations/boe"
PULL_TITLE = "Update confirmed BOE migration history"


class PublisherError(RuntimeError):
    """An expected publishing operation failed."""


def required(name: str) -> str:
    value = os.environ.get(name, "").strip()
    if not value:
        raise PublisherError(f"Required configuration is missing: {name}")
    return value


def request(
    method: str,
    url: str,
    token: str,
    body: dict[str, Any] | None = None,
) -> Any:
    headers = {
        "Accept": "application/vnd.github+json",
        "Authorization": f"Bearer {token}",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "Turnix-BOE-Publisher",
    }
    data = json.dumps(body).encode() if body is not None else None
    if data is not None:
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=30) as response:
            if response.status == 204:
                return None
            return json.load(response)
    except urllib.error.HTTPError as error:
        detail = error.read(2048).decode("utf-8", errors="replace")
        raise PublisherError(
            f"GitHub API returned HTTP {error.code} for {method} {url}: {detail}"
        ) from error
    except (TimeoutError, urllib.error.URLError) as error:
        raise PublisherError(f"GitHub API request failed for {method} {url}.") from error


def installation_token(app_id: str, installation_id: str, private_key_path: Path) -> str:
    private_key = private_key_path.read_text(encoding="utf-8")
    now = datetime.now(UTC)
    signed_jwt = jwt.encode(
        {
            "iat": int(now.timestamp()) - 30,
            "exp": int((now + timedelta(minutes=8)).timestamp()),
            "iss": app_id,
        },
        private_key,
        algorithm="RS256",
    )
    result = request(
        "POST",
        f"{API_ROOT}/app/installations/{installation_id}/access_tokens",
        signed_jwt,
        {},
    )
    token = result.get("token")
    if not isinstance(token, str) or not token:
        raise PublisherError("GitHub did not return an installation token.")
    return token


def run_git(directory: Path, token: str, *args: str) -> str:
    credential = base64.b64encode(f"x-access-token:{token}".encode()).decode()
    environment = os.environ.copy()
    environment.update(
        {
            "GIT_CONFIG_COUNT": "2",
            "GIT_CONFIG_KEY_0": "http.https://github.com/.extraheader",
            "GIT_CONFIG_VALUE_0": f"AUTHORIZATION: basic {credential}",
            "GIT_CONFIG_KEY_1": "commit.gpgsign",
            "GIT_CONFIG_VALUE_1": "true",
        }
    )
    result = subprocess.run(
        ["git", "-C", str(directory), *args],
        check=False,
        capture_output=True,
        text=True,
        env=environment,
    )
    if result.returncode:
        raise PublisherError(f"Git operation failed: {result.stderr[-2000:]}")
    return result.stdout.strip()


def merge_when_ready(
    pull_api: str,
    pull_number: int,
    repository: str,
    expected_sha: str,
    publisher_login: str,
    token: str,
) -> None:
    pull = request("GET", f"{pull_api}/{pull_number}", token)
    if (
        pull["user"]["login"].lower() != publisher_login
        or pull["head"]["repo"]["full_name"] != repository
        or pull["head"]["ref"] != BRANCH
        or pull["base"]["ref"] != "development"
    ):
        raise PublisherError("The migration PR does not belong to the configured publisher.")
    if pull["head"]["sha"] != expected_sha or pull.get("mergeable") is not True:
        LOG.info("Migration PR #%s is waiting for a mergeable revision.", pull_number)
        return
    try:
        merged = request(
            "PUT",
            f"{pull_api}/{pull_number}/merge",
            token,
            {"sha": expected_sha, "merge_method": "squash"},
        )
    except PublisherError as error:
        cause = error.__cause__
        if isinstance(cause, urllib.error.HTTPError) and cause.code in {405, 409}:
            LOG.info("GitHub is not ready to merge migration PR #%s.", pull_number)
            return
        raise
    if not merged.get("merged"):
        raise PublisherError("GitHub did not merge the migration PR.")
    LOG.info("Merged migration PR #%s.", pull_number)


def publish_once() -> None:
    repository = required("TURNIX_PUBLISHER_REPOSITORY")
    if "/" not in repository or repository.count("/") != 1:
        raise PublisherError("TURNIX_PUBLISHER_REPOSITORY must be owner/repository.")
    publisher_login = required("TURNIX_PUBLISHER_LOGIN").lower()
    app_id = required("TURNIX_PUBLISHER_APP_ID")
    installation_id = required("TURNIX_PUBLISHER_INSTALLATION_ID")
    key_path = Path(required("TURNIX_PUBLISHER_PRIVATE_KEY_FILE"))
    signing_key = Path(required("TURNIX_PUBLISHER_SSH_SIGNING_KEY_FILE"))
    if not key_path.is_file() or not signing_key.is_file():
        raise PublisherError("GitHub App and SSH signing key files must be readable.")
    base = os.environ.get("TURNIX_PUBLISHER_BASE_BRANCH", "development")
    if base != "development":
        raise PublisherError("The BOE publisher base branch must be development.")
    token = installation_token(app_id, installation_id, key_path)

    with tempfile.TemporaryDirectory(prefix="turnix-boe-publish-") as temp:
        root = Path(temp)
        checkout = root / "turnix"
        run_git(
            root,
            token,
            "clone",
            "--branch",
            base,
            "--single-branch",
            f"https://github.com/{repository}.git",
            str(checkout),
        )
        run_git(checkout, token, "config", "user.name", "Turnix BOE Publisher")
        run_git(
            checkout,
            token,
            "config",
            "user.email",
            "turnix-boe-publisher[bot]@users.noreply.github.com",
        )
        run_git(checkout, token, "config", "gpg.format", "ssh")
        run_git(checkout, token, "config", "user.signingkey", str(signing_key))

        archive = checkout / "migrations/boe"
        archive.mkdir(parents=True, exist_ok=True)
        bundle = root / "confirmed-boe.tar"
        export_environment = os.environ.copy()
        export_environment["TURNIX_MIGRATIONS_DIR"] = "/var/lib/turnix/migrations"
        with bundle.open("wb") as target:
            result = subprocess.run(
                ["/app/.venv/bin/turnix", "export-migrations"],
                check=False,
                stdout=target,
                stderr=subprocess.PIPE,
                env=export_environment,
            )
        if result.returncode:
            raise PublisherError("Turnix could not export the confirmed BOE chain.")
        check = subprocess.run(
            [
                "/app/.venv/bin/turnix",
                "import-migrations",
                str(bundle),
                "--archive-dir",
                str(archive),
                "--check",
            ],
            check=False,
            capture_output=True,
            text=True,
        )
        if check.returncode:
            raise PublisherError(
                "The confirmed BOE export does not extend the configured repository."
            )
        if check.stdout.strip() == "Would append 0 BOE revisions.":
            LOG.info("The repository already contains every confirmed BOE revision.")
            return

        run_git(checkout, token, "checkout", "-B", BRANCH)
        append = subprocess.run(
            [
                "/app/.venv/bin/turnix",
                "import-migrations",
                str(bundle),
                "--archive-dir",
                str(archive),
            ],
            check=False,
            capture_output=True,
            text=True,
        )
        if append.returncode:
            raise PublisherError("The confirmed BOE export could not be imported.")
        revisions_added = int(append.stdout.split()[1])
        run_git(checkout, token, "add", "migrations/boe/versions", "migrations/boe/payloads")
        if not run_git(checkout, token, "status", "--porcelain"):
            LOG.info("No new BOE revision files to publish.")
            return
        branch_ref = f"refs/heads/{BRANCH}"
        remote = run_git(checkout, token, "ls-remote", "--refs", "origin", branch_ref)
        previous_sha = remote.split()[0] if remote else ""
        parent_sha = run_git(checkout, token, "rev-parse", "HEAD")
        staged_tree = run_git(checkout, token, "write-tree")
        expected_sha = previous_sha
        if previous_sha:
            run_git(checkout, token, "fetch", "--no-tags", "origin", branch_ref)
            current = run_git(checkout, token, "show", "-s", "--format=%P %T", previous_sha)
        else:
            current = ""
        if current != f"{parent_sha} {staged_tree}":
            run_git(checkout, token, "commit", "-S", "-m", PULL_TITLE)
            expected_sha = run_git(checkout, token, "rev-parse", "HEAD")
            run_git(
                checkout, token, "push", f"--force-with-lease={branch_ref}:{previous_sha}",
                "origin", f"HEAD:{branch_ref}",
            )

    pull_api = f"{API_ROOT}/repos/{repository}/pulls"
    head = urllib.parse.quote(repository.split("/")[0] + ":" + BRANCH)
    open_pulls = request(
        "GET",
        f"{pull_api}?state=open&head={head}&base={base}",
        token,
    )
    if open_pulls:
        pull_request = open_pulls[0]
    else:
        pull_request = request(
            "POST",
            pull_api,
            token,
            {
                "title": PULL_TITLE,
                "head": BRANCH,
                "base": base,
                "body": (
                    "Automated publication of BOE revisions confirmed in the "
                    "configured Turnix instance."
                ),
                "maintainer_can_modify": False,
            },
        )
    merge_when_ready(
        pull_api, pull_request["number"], repository, expected_sha, publisher_login, token
    )
    LOG.info(
        "BOE history PR %s is ready with %s new revisions.",
        pull_request["html_url"],
        revisions_added,
    )


def main() -> None:
    logging.basicConfig(
        level=os.environ.get("LOG_LEVEL", "INFO"),
        format="%(asctime)s %(levelname)s %(message)s",
    )
    interval = int(os.environ.get("TURNIX_PUBLISHER_INTERVAL_SECONDS", "900"))
    if interval < 60:
        raise PublisherError("TURNIX_PUBLISHER_INTERVAL_SECONDS must be at least 60.")
    while True:
        try:
            publish_once()
        except PublisherError as error:
            LOG.error("%s", error)
        except Exception:
            LOG.exception("Unexpected migration publishing failure.")
        time.sleep(interval)


if __name__ == "__main__":
    try:
        main()
    except PublisherError as error:
        LOG.error("%s", error)
        raise SystemExit(1) from error
