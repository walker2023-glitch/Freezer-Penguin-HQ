"""Rate limits, upload caps, and the Render health check."""

import os
import uuid

os.environ.setdefault("GEMINI_API_KEY", "test-ci-placeholder")
os.environ.setdefault("DATABASE_URL", "sqlite:///./test_ci.db")
os.environ.setdefault("AUTH_TOKEN_SECRET", "test-only-auth-secret")

from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402
from app.rate_limit import reset_rate_limits  # noqa: E402


def _client() -> TestClient:
    return TestClient(app)


def _login(client: TestClient) -> dict:
    email = f"harden-{uuid.uuid4().hex}@example.com"
    password = "test-pass-123"
    registered = client.post("/api/v1/auth/register", json={"email": email, "password": password})
    assert registered.status_code == 201, registered.text
    logged_in = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert logged_in.status_code == 200, logged_in.text
    body = logged_in.json()
    return {
        "user_id": body["user_id"],
        "headers": {"Authorization": f"Bearer {body['access_token']}"},
    }


def test_health_returns_ok_without_gemini_requirement():
    response = _client().get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_auth_rate_limit_returns_429_with_retry_after(monkeypatch):
    monkeypatch.setenv("AUTH_RATE_LIMIT", "2")
    monkeypatch.setenv("AUTH_RATE_WINDOW_SECONDS", "60")
    reset_rate_limits()
    client = _client()
    payload = {"email": "nobody@example.com", "password": "wrong-password"}
    assert client.post("/api/v1/auth/login", json=payload).status_code == 401
    assert client.post("/api/v1/auth/login", json=payload).status_code == 401
    blocked = client.post("/api/v1/auth/login", json=payload)
    assert blocked.status_code == 429
    assert blocked.headers.get("retry-after")
    assert "Too many requests" in blocked.json()["detail"]


def test_recipe_route_rate_limit_returns_429(monkeypatch):
    monkeypatch.setenv("AI_RATE_LIMIT", "2")
    monkeypatch.setenv("AI_RATE_WINDOW_SECONDS", "3600")
    reset_rate_limits()
    client = _client()
    user = _login(client)
    path = f"/api/v1/recipes/suggestions/{user['user_id']}"
    assert client.get(path, headers=user["headers"]).status_code == 200
    assert client.get(path, headers=user["headers"]).status_code == 200
    blocked = client.get(path, headers=user["headers"])
    assert blocked.status_code == 429
    assert blocked.headers.get("retry-after")
    assert "Too many requests" in blocked.json()["detail"]


def test_upload_rejects_bad_mime_and_oversized_payload(monkeypatch):
    monkeypatch.setenv("MAX_UPLOAD_BYTES", "16")
    client = _client()
    user = _login(client)
    household = client.post(
        "/api/v1/households",
        headers={**user["headers"], "Content-Type": "application/json"},
        json={"name": "Upload flat"},
    )
    assert household.status_code == 201, household.text
    defaults = client.get("/api/v1/households/defaults", headers=user["headers"])
    assert defaults.status_code == 200, defaults.text
    location_id = defaults.json()["location_id"]
    unit_id = defaults.json()["unit_id"]
    url = f"/api/v1/inventory/scan-leftover?location_id={location_id}&unit_id={unit_id}"

    bad_mime = client.post(
        url,
        headers=user["headers"],
        files={"image": ("notes.txt", b"not-an-image", "text/plain")},
    )
    assert bad_mime.status_code == 415

    oversized = client.post(
        url,
        headers=user["headers"],
        files={"image": ("meal.jpg", b"0123456789abcdefOVERFLOW", "image/jpeg")},
    )
    assert oversized.status_code == 413
