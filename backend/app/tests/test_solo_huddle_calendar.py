"""Solo inventory, Huddle posts, and calendar planning checks."""

import os
import uuid
from datetime import date, timedelta

os.environ.setdefault("GEMINI_API_KEY", "test-ci-placeholder")
os.environ.setdefault("DATABASE_URL", "sqlite:///./test_ci.db")
os.environ.setdefault("AUTH_TOKEN_SECRET", "test-only-auth-secret")

from fastapi.testclient import TestClient  # noqa: E402

from app.database import SessionLocal  # noqa: E402
from app.main import app  # noqa: E402
from app.models import DBBarcodeMaster, DBCategory  # noqa: E402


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
        "email": email,
        "headers": {"Authorization": f"Bearer {body['access_token']}"},
    }


def _defaults(client: TestClient, headers: dict) -> dict:
    response = client.get("/api/v1/households/defaults", headers=headers)
    assert response.status_code == 200, response.text
    return response.json()


def test_solo_user_can_use_inventory_without_household():
    client = _client()
    user = _register_and_login(client, "solo")

    me = client.get("/api/v1/me", headers=user["headers"])
    assert me.status_code == 200, me.text
    assert me.json()["households"] == []

    defaults = _defaults(client, user["headers"])
    assert defaults["household_id"] is None
    assert defaults["location_name"] == "Kitchen"

    created = client.post(
        "/api/v1/inventory/",
        headers={**user["headers"], "Content-Type": "application/json"},
        json={
            "product_name": "Frozen Peas",
            "quantity": 2,
            "expiration_date": "2026-12-30",
            "location_id": defaults["location_id"],
            "unit_id": defaults["unit_id"],
        },
    )
    assert created.status_code == 201, created.text
    item_id = created.json()["item_id"]

    listed = client.get("/api/v1/inventory", headers=user["headers"])
    assert listed.status_code == 200, listed.text
    assert [row["product_name"] for row in listed.json()] == ["Frozen Peas"]

    patched = client.patch(
        f"/api/v1/inventory/{item_id}",
        headers={**user["headers"], "Content-Type": "application/json"},
        json={"quantity": 1},
    )
    assert patched.status_code == 200, patched.text
    assert patched.json()["quantity"] == 1

    outsider = _register_and_login(client, "solo-outsider")
    stolen = client.get("/api/v1/inventory", headers=outsider["headers"])
    assert stolen.status_code == 200
    assert stolen.json() == []
    stolen_patch = client.patch(
        f"/api/v1/inventory/{item_id}",
        headers={**outsider["headers"], "Content-Type": "application/json"},
        json={"quantity": 9},
    )
    assert stolen_patch.status_code == 404


def test_creating_household_keeps_solo_inventory():
    client = _client()
    user = _register_and_login(client, "solo-then-household")
    defaults = _defaults(client, user["headers"])
    created = client.post(
        "/api/v1/inventory/",
        headers={**user["headers"], "Content-Type": "application/json"},
        json={
            "product_name": "Yogurt",
            "quantity": 1,
            "expiration_date": "2026-12-28",
            "location_id": defaults["location_id"],
            "unit_id": defaults["unit_id"],
        },
    )
    assert created.status_code == 201, created.text

    household = client.post(
        "/api/v1/households",
        headers={**user["headers"], "Content-Type": "application/json"},
        json={"name": "Optional flat"},
    )
    assert household.status_code == 201, household.text

    listed = client.get("/api/v1/inventory", headers=user["headers"])
    assert listed.status_code == 200, listed.text
    assert [row["product_name"] for row in listed.json()] == ["Yogurt"]


def test_barcode_catalog_lookup_prefills_from_cache():
    client = _client()
    user = _register_and_login(client, "barcode-lookup")
    db = SessionLocal()
    try:
        if db.query(DBCategory).filter(DBCategory.category_id == 8).first() is None:
            db.add(DBCategory(category_id=8, category_name="General"))
            db.commit()
        upc = f"9{uuid.uuid4().hex[:11]}"
        db.add(
            DBBarcodeMaster(
                UPC=upc,
                product_name="Cached Oats",
                brand="Penguin Mills",
                default_shelf_life=90,
                category_id=8,
            )
        )
        db.commit()
    finally:
        db.close()

    lookup = client.get(f"/api/v1/inventory/barcode/{upc}", headers=user["headers"])
    assert lookup.status_code == 200, lookup.text
    body = lookup.json()
    assert body["product_name"] == "Cached Oats"
    assert body["cached"] is True

    defaults = _defaults(client, user["headers"])
    added = client.post(
        f"/api/v1/inventory/barcode/{upc}?location_id={defaults['location_id']}&unit_id={defaults['unit_id']}",
        headers=user["headers"],
    )
    assert added.status_code == 201, added.text
    assert added.json()["product_name"] == "Cached Oats"


def test_huddle_posts_are_persisted_and_owned():
    client = _client()
    author = _register_and_login(client, "huddle-author")
    reader = _register_and_login(client, "huddle-reader")

    created = client.post(
        "/api/v1/huddle/posts",
        headers={**author["headers"], "Content-Type": "application/json"},
        json={"body": "Made soup from the leftover chicken."},
    )
    assert created.status_code == 201, created.text
    post_id = created.json()["post_id"]
    assert created.json()["author_email"] == author["email"]

    listed = client.get("/api/v1/huddle/posts", headers=reader["headers"])
    assert listed.status_code == 200, listed.text
    bodies = [row["body"] for row in listed.json()]
    assert "Made soup from the leftover chicken." in bodies

    forbidden = client.delete(
        f"/api/v1/huddle/posts/{post_id}",
        headers=reader["headers"],
    )
    assert forbidden.status_code == 403

    deleted = client.delete(
        f"/api/v1/huddle/posts/{post_id}",
        headers=author["headers"],
    )
    assert deleted.status_code == 204

    after = client.get("/api/v1/huddle/posts", headers=author["headers"])
    assert post_id not in [row["post_id"] for row in after.json()]


def test_calendar_meal_and_grocery_entries_and_ics_export():
    client = _client()
    user = _register_and_login(client, "planner")
    meal_day = (date.today() + timedelta(days=1)).isoformat()
    grocery_day = (date.today() + timedelta(days=2)).isoformat()

    meal = client.post(
        "/api/v1/calendar/",
        headers={**user["headers"], "Content-Type": "application/json"},
        json={
            "entry_kind": "meal",
            "title": "Salmon rice bowls",
            "planned_date": meal_day,
            "meal_slot": "dinner",
            "notes": "Use salmon first",
        },
    )
    assert meal.status_code == 201, meal.text
    meal_id = meal.json()["entry_id"]
    assert meal.json()["source"] == "manual"
    assert meal.json()["household_id"] is None

    grocery = client.post(
        "/api/v1/calendar/",
        headers={**user["headers"], "Content-Type": "application/json"},
        json={
            "entry_kind": "grocery",
            "title": "Weekend shop",
            "planned_date": grocery_day,
            "grocery_items": "Milk\nSpinach",
        },
    )
    assert grocery.status_code == 201, grocery.text

    listed = client.get("/api/v1/calendar/", headers=user["headers"])
    assert listed.status_code == 200, listed.text
    titles = [row["title"] for row in listed.json()]
    assert titles == ["Salmon rice bowls", "Weekend shop"]

    patched = client.patch(
        f"/api/v1/calendar/{meal_id}",
        headers={**user["headers"], "Content-Type": "application/json"},
        json={"title": "Salmon bowls"},
    )
    assert patched.status_code == 200, patched.text
    assert patched.json()["title"] == "Salmon bowls"

    exported = client.get("/api/v1/calendar/export.ics", headers=user["headers"])
    assert exported.status_code == 200, exported.text
    assert "BEGIN:VCALENDAR" in exported.text
    assert "Salmon bowls" in exported.text
    assert "Weekend shop" in exported.text

    outsider = _register_and_login(client, "planner-outsider")
    stolen = client.patch(
        f"/api/v1/calendar/{meal_id}",
        headers={**outsider["headers"], "Content-Type": "application/json"},
        json={"title": "Stolen"},
    )
    assert stolen.status_code == 404

    deleted = client.delete(f"/api/v1/calendar/{meal_id}", headers=user["headers"])
    assert deleted.status_code == 204
