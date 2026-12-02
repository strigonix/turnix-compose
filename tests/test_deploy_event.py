import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from validate_deploy_event import deployment_request  # noqa: E402

APP = "strigonix-deploy[bot]"


def event(component, repository, version="0.7.1", sender=APP, sender_type="Bot"):
    return {
        "action": "turnix-release",
        "sender": {"login": sender, "type": sender_type},
        "client_payload": {"component": component, "repository": repository, "version": version},
    }


@pytest.mark.parametrize("component", ["turnix", "turnix-admin"])
def test_accepts_the_app_and_derives_the_image(component):
    payload = event(component, f"strigonix/{component}")
    request = deployment_request(payload, APP)
    assert request == {**payload["client_payload"], "image": f"ghcr.io/strigonix/{component}:0.7.1"}


@pytest.mark.parametrize(
    "payload",
    [
        event("turnix-admin", "strigonix/turnix"),
        event("turnix", "someone/turnix"),
        event("turnix", "strigonix/turnix", "latest"),
        event("turnix", "strigonix/turnix", "0.7.1; echo unexpected"),
        event("turnix", "strigonix/turnix", None),
        event("turnix", "strigonix/turnix", sender="another[bot]"),
        event("turnix", "strigonix/turnix", sender_type="User"),
    ],
)
def test_rejects_invalid_origins_and_parameters(payload):
    with pytest.raises(ValueError):
        deployment_request(payload, APP)


def test_requires_sender_configuration_and_exact_payload_fields():
    payload = event("turnix", "strigonix/turnix")
    with pytest.raises(ValueError):
        deployment_request(payload, "")
    payload["client_payload"]["image"] = "untrusted/image"
    with pytest.raises(ValueError):
        deployment_request(payload, APP)
