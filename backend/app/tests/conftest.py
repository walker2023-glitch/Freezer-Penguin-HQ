"""Reset in-memory rate limits so ordinary tests do not trip 429 responses."""

import os

os.environ.setdefault("GEMINI_API_KEY", "test-ci-placeholder")
os.environ.setdefault("DATABASE_URL", "sqlite:///./test_ci.db")
os.environ.setdefault("AUTH_TOKEN_SECRET", "test-only-auth-secret")

import pytest  # noqa: E402

from app.rate_limit import reset_rate_limits  # noqa: E402


@pytest.fixture(autouse=True)
def _reset_rate_limits():
    reset_rate_limits()
    yield
    reset_rate_limits()
