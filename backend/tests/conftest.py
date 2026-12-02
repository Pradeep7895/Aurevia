import os

# Tests never send real emails or enqueue real worker jobs (both check APP_ENV),
# and stay isolated from developer .env Super Admin identity settings unless explicitly mocked.
os.environ["APP_ENV"] = "test"
os.environ["AUREVIA_SUPER_ADMIN_EMAIL"] = ""
os.environ["AUREVIA_SUPER_ADMIN_GOOGLE_SUB"] = ""

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.core.db import get_engine
from app.core.redis import get_redis
from app.main import create_app


def pytest_configure(config: pytest.Config) -> None:
    config.addinivalue_line(
        "markers", "integration: needs real Postgres + Redis (set RUN_INTEGRATION=1)"
    )


def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    if os.getenv("RUN_INTEGRATION") == "1":
        return
    skip = pytest.mark.skip(reason="set RUN_INTEGRATION=1 to run integration tests")
    for item in items:
        if "integration" in item.keywords:
            item.add_marker(skip)


@pytest.fixture
def settings() -> Settings:
    return Settings(app_env="test")


@pytest.fixture
def app(settings: Settings) -> FastAPI:
    """App without lifespan side effects; DB/Redis deps replaced by placeholders."""
    application = create_app(settings)
    application.dependency_overrides[get_engine] = lambda: object()
    application.dependency_overrides[get_redis] = lambda: object()
    return application


@pytest.fixture
def client(app: FastAPI) -> TestClient:
    # Not used as a context manager -> lifespan (real connections) does not run.
    return TestClient(app, raise_server_exceptions=False)
