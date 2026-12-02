"""Validate the GitHub App sender and resolve a deployment request."""

import json
import re
import sys
from pathlib import Path

from check_release import version_tuple

REPOSITORIES = {
    "turnix": "strigonix/turnix",
    "turnix-admin": "strigonix/turnix-admin",
}


def deployment_request(event: dict, expected_sender: str) -> dict[str, str]:
    sender = event.get("sender") or {}
    if (
        event.get("action") != "turnix-release"
        or not re.fullmatch(r"[a-z0-9][a-z0-9-]*\[bot\]", expected_sender, re.IGNORECASE)
        or not isinstance(sender, dict)
        or sender.get("type") != "Bot"
        or str(sender.get("login", "")).casefold() != expected_sender.casefold()
    ):
        raise ValueError("The deployment request must come from the configured dispatch App.")
    payload = event.get("client_payload")
    if not isinstance(payload, dict) or set(payload) != {"repository", "component", "version"}:
        raise ValueError("Expected repository, component and version in deployment request.")
    component = payload["component"]
    repository = payload["repository"]
    version = payload["version"]
    if not all(isinstance(value, str) for value in (component, repository, version)):
        raise ValueError("Deployment parameters must be strings.")
    if REPOSITORIES.get(component) != repository:
        raise ValueError("The repository is not authorized to deploy this component.")
    version_tuple(version)
    return {
        "repository": repository,
        "component": component,
        "version": version,
        "image": f"ghcr.io/{repository}:{version}",
    }


def main() -> None:
    try:
        event = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
        print(json.dumps(deployment_request(event, sys.argv[2])))
    except (OSError, ValueError) as error:
        raise SystemExit(str(error)) from error


if __name__ == "__main__":
    main()
