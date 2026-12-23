"""Household sharing, isolation, and route-auth checks.

These tests import the FastAPI app, so DATABASE_URL, AUTH_TOKEN_SECRET, and
GEMINI_API_KEY must be set before collection. CI supplies dummy values and a
SQLite URL. No Neon database and no paid API are contacted.
"""

import os
import uuid

os.environ.setdefault("GEMINI_API_KEY", "test-ci-placeholder")
os.environ.setdefault("DATABASE_URL", "sqlite:///./test_ci.db")
os.environ.setdefault("AUTH_TOKEN_SECRET", "test-only-auth-secret")

from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402

ANALYTICS_PATHS = (
    "/api/v1/analytics/days-until-expiry",
    "/api/v1/analytics/ready-to-cook-recipes",
    "/api/v1/analytics/pantry-health",
    "/api/v1/analytics/missing-ingredients",
    "/api/v1/analytics/storage-zone-counts",
    "/api/v1/analytics/high-priority-alert",
    "/api/v1/analytics/culinary-greatest-hits",
    "/api/v1/analytics/pantry-insights",
)


def _client() -> TestClient:
    return TestClient(app)


def _register_and_login(client: TestClient, label: str) -> dict:
    email = f"{label}-{uuid.uuid4().hex}@example.com"
    password = "test-pass-123"
    registered = client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": password},
    )
    assert registered.status_code == 201, registered.text
    logged_in = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": password},
    )
    assert logged_in.status_code == 200, logged_in.text
    body = logged_in.json()
    return {
        "user_id": body["user_id"],
        "headers": {"Authorization": f"Bearer {body['access_token']}"},
    }


def _create_household(client: TestClient, headers: dict, name: str) -> int:
    response = client.post(
        "/api/v1/households",
        headers={**headers, "Content-Type": "application/json"},
        json={"name": name},
    )
    assert response.status_code == 201, response.text
    return response.json()["household_id"]


def _household_defaults(client: TestClient, headers: dict) -> dict:
    response = client.get("/api/v1/households/defaults", headers=headers)
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["location_name"] == "Kitchen"
    assert body["unit_name"] == "count"
    assert body["location_id"] >= 1
    assert body["unit_id"] >= 1
    return body


def _add_item(client: TestClient, headers: dict, name: str, quantity: int, expiry: str) -> dict:
    defaults = _household_defaults(client, headers)
    response = client.post(
        "/api/v1/inventory/",
        headers={**headers, "Content-Type": "application/json"},
        json={
            "product_name": name,
            "quantity": quantity,
            "expiration_date": expiry,
            "location_id": defaults["location_id"],
            "unit_id": defaults["unit_id"],
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


def test_two_accounts_share_inventory_sorted_by_expiry():
    client = _client()
    user_a = _register_and_login(client, "owner")
    user_b = _register_and_login(client, "roommate")

    household_id = _create_household(client, user_a["headers"], "Apartment")
    invite = client.post(
        f"/api/v1/households/{household_id}/invites",
        headers={**user_a["headers"], "Content-Type": "application/json"},
        json={"expires_in_days": 2},
    )
    assert invite.status_code == 201, invite.text
    code = invite.json()["invite_code"]

    accepted = client.post(
        f"/api/v1/household-invites/{code}/accept",
        headers=user_b["headers"],
    )
    assert accepted.status_code == 200, accepted.text

    later = _add_item(client, user_a["headers"], "Rice", 2, "2026-12-30")
    sooner = _add_item(client, user_b["headers"], "Milk", 2, "2026-12-24")

    for user in (user_a, user_b):
        listed = client.get("/api/v1/inventory", headers=user["headers"])
        assert listed.status_code == 200, listed.text
        names = [row["product_name"] for row in listed.json()]
        assert names == ["Milk", "Rice"]
        assert listed.json()[0]["expiration_date"] <= listed.json()[1]["expiration_date"]

    used = client.post(
        f"/api/v1/inventory/{sooner['item_id']}/use",
        headers={**user_b["headers"], "Content-Type": "application/json"},
        json={"quantity": 1},
    )
    assert used.status_code == 200, used.text
    assert used.json()["quantity"] == 1

    owner_view = client.get("/api/v1/inventory", headers=user_a["headers"])
    milk = next(row for row in owner_view.json() if row["item_id"] == sooner["item_id"])
    assert milk["quantity"] == 1
    assert later["item_id"] != sooner["item_id"]


def test_outsider_cannot_read_or_mutate_household_inventory():
    client = _client()
    user_a = _register_and_login(client, "host")
    user_c = _register_and_login(client, "outsider")
    household_id = _create_household(client, user_a["headers"], "Private flat")
    item = _add_item(client, user_a["headers"], "Eggs", 3, "2026-12-28")
    _create_household(client, user_c["headers"], "Other flat")

    outsider_list = client.get("/api/v1/inventory", headers=user_c["headers"])
    assert outsider_list.status_code == 200, outsider_list.text
    assert outsider_list.json() == []

    stolen_use = client.post(
        f"/api/v1/inventory/{item['item_id']}/use",
        headers={**user_c["headers"], "Content-Type": "application/json"},
        json={"quantity": 1},
    )
    assert stolen_use.status_code in (403, 404)

    stolen_patch = client.patch(
        f"/api/v1/inventory/{item['item_id']}",
        headers={**user_c["headers"], "Content-Type": "application/json"},
        json={"quantity": 1},
    )
    assert stolen_patch.status_code in (403, 404)

    stolen_invite = client.post(
        f"/api/v1/households/{household_id}/invites",
        headers={**user_c["headers"], "Content-Type": "application/json"},
        json={"expires_in_days": 1},
    )
    assert stolen_invite.status_code == 403

    still_there = client.get("/api/v1/inventory", headers=user_a["headers"])
    eggs = next(row for row in still_there.json() if row["item_id"] == item["item_id"])
    assert eggs["quantity"] == 3


def test_analytics_and_recipes_require_auth_and_reject_other_users():
    client = _client()
    user_a = _register_and_login(client, "analytics-owner")
    user_c = _register_and_login(client, "analytics-outsider")

    for path in ANALYTICS_PATHS:
        anonymous = client.get(path, params={"user_id": user_a["user_id"]})
        assert anonymous.status_code == 401, path

        forbidden = client.get(
            path,
            params={"user_id": user_a["user_id"]},
            headers=user_c["headers"],
        )
        assert forbidden.status_code == 403, path

    anonymous_recipe = client.get(f"/api/v1/recipes/suggestions/{user_a['user_id']}")
    assert anonymous_recipe.status_code == 401

    forbidden_recipe = client.get(
        f"/api/v1/recipes/suggestions/{user_a['user_id']}",
        headers=user_c["headers"],
    )
    assert forbidden_recipe.status_code == 403

    own_recipe = client.get(
        f"/api/v1/recipes/suggestions/{user_c['user_id']}",
        headers=user_c["headers"],
    )
    # No named expiring barcode items, so the route returns before Spoonacular.
    assert own_recipe.status_code == 200, own_recipe.text


def test_authenticated_analytics_return_200_for_seeded_inventory():
    from datetime import date, timedelta

    client = _client()
    user = _register_and_login(client, "analytics-live")
    _create_household(client, user["headers"], "Analytics flat")
    soon = (date.today() + timedelta(days=2)).isoformat()
    later = (date.today() + timedelta(days=20)).isoformat()
    _add_item(client, user["headers"], "Milk", 2, soon)
    _add_item(client, user["headers"], "Rice", 1, later)

    for path in ANALYTICS_PATHS:
        response = client.get(
            path,
            params={"user_id": user["user_id"]},
            headers=user["headers"],
        )
        assert response.status_code == 200, f"{path}: {response.text}"

    expiry_rows = client.get(
        "/api/v1/analytics/days-until-expiry",
        params={"user_id": user["user_id"]},
        headers=user["headers"],
    ).json()
    names = {row["product_name"] for row in expiry_rows}
    assert {"Milk", "Rice"} <= names

    health = client.get(
        "/api/v1/analytics/pantry-health",
        params={"user_id": user["user_id"]},
        headers=user["headers"],
    ).json()
    assert health["total"] >= 2
    assert health["use_soon"] >= 1
    assert health["safe"] >= 1

    zones = client.get(
        "/api/v1/analytics/storage-zone-counts",
        params={"user_id": user["user_id"]},
        headers=user["headers"],
    ).json()
    assert any(row["zone_name"] == "Kitchen" and row["item_count"] >= 2 for row in zones)

    insights = client.get(
        "/api/v1/analytics/pantry-insights",
        params={"user_id": user["user_id"]},
        headers=user["headers"],
    ).json()
    assert insights["pantry_health"]["total"] >= 2


def test_app_boots_without_gemini_api_key():
    import subprocess
    import sys

    env = os.environ.copy()
    env.pop("GEMINI_API_KEY", None)
    env["DATABASE_URL"] = "sqlite:////tmp/fp_boot_no_gemini.db"
    env["AUTH_TOKEN_SECRET"] = "test-only-auth-secret"
    env["PYTHONPATH"] = os.pathsep.join(
        [p for p in sys.path if p] + [env.get("PYTHONPATH", "")]
    )
    completed = subprocess.run(
        [
            sys.executable,
            "-c",
            "from app.main import app; print(app.title)",
        ],
        cwd=os.path.join(os.path.dirname(__file__), "..", ".."),
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert completed.returncode == 0, completed.stderr
    assert "Freezer Penguin" in completed.stdout


def test_cors_rejects_unknown_origin_and_allows_local_dev_origin():
    client = _client()
    blocked = client.get("/", headers={"Origin": "https://evil.example"})
    assert blocked.status_code == 200
    assert blocked.headers.get("access-control-allow-origin") != "*"
    assert blocked.headers.get("access-control-allow-origin") != "https://evil.example"

    allowed = client.get("/", headers={"Origin": "http://localhost:3000"})
    assert allowed.status_code == 200
    assert allowed.headers.get("access-control-allow-origin") == "http://localhost:3000"
