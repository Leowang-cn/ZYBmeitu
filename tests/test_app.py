import json
from unittest.mock import patch

import pytest

from app import create_app
from meitu_client import build_task_payload


@pytest.fixture()
def client():
    app = create_app({"TESTING": True})
    return app.test_client()


def test_health(client):
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.get_json() == {"status": "ok"}


def test_configs_expose_three_capabilities_without_upload(client):
    data = client.get("/api/configs").get_json()
    assert len(data["capabilities"]) == 3
    assert data["supported_containers"] == ["mp4", "mov"]
    assert data["upload_enabled"] is False


def test_status_requires_post_and_credentials(client):
    assert client.get("/api/status").status_code == 405
    response = client.post("/api/status", json={"task_id": "task-1"})
    assert response.status_code == 400
    assert response.get_json()["code"] == "VALIDATION_ERROR"


def test_basic_payload_matches_official_shape():
    payload = build_task_payload(
        "video_super_resolution",
        "https://example.com/input.mp4",
        {"assign_degree": 75, "sharp_degree": 4, "sr_rate": 1.5},
    )
    assert payload["sync_timeout"] == -1
    assert payload["task_type"] == "formula"
    assert payload["init_images"][0]["profile"] == {
        "media_profiles": {"media_data_type": "url"}
    }
    assert json.loads(payload["params"])["parameter"]["assign_degree"] == 75


def test_pro_payload_places_parameters_in_profile():
    payload = build_task_payload(
        "portrait_enhancement_pro",
        "https://example.com/input.mov",
        {"version": "v1", "assign_degree": 60, "sr_mode": 2},
    )
    profile = payload["init_images"][0]["profile"]
    assert profile["version"] == "v1"
    assert profile["media_profiles"]["sr_mode"] == 2
    assert json.loads(payload["params"]) == {
        "parameter": {"media_data_type": "url"}
    }


def test_submit_forwards_validated_payload(client):
    upstream = {"code": 0, "data": {"status": 9, "task_id": "task-1"}}
    with patch("app.MeituClient.submit", return_value=upstream) as submit:
        response = client.post(
            "/api/submit",
            json={
                "ak": "access",
                "sk": "secret",
                "capability": "portrait_enhancement_basic",
                "video_url": "https://example.com/input.mp4",
                "params": {},
            },
        )
    assert response.status_code == 200
    assert response.get_json() == upstream
    assert submit.call_args.args[0]["sync_timeout"] == -1


def test_upload_policy_is_explicitly_unavailable(client):
    response = client.post(
        "/api/upload-policy",
        json={"ak": "access", "sk": "secret", "suffix": "mp4"},
    )
    assert response.status_code == 503
    assert response.get_json()["code"] == "UPLOAD_POLICY_UNVERIFIED"