from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from api_server.app import create_app
from api_server.engine import MockEngine
from api_server.fixtures import MemoryStore
from api_server.settings import Settings


@pytest.fixture
def repo_tests() -> Path:
    return Path(__file__).resolve().parent


@pytest.fixture
def settings(tmp_path: Path, repo_tests: Path) -> Settings:
    return Settings(
        openapi_dir=repo_tests / "data",
        store="memory",
        store_path=tmp_path / "store.json",
        table_name="",
        api_key="",
        aws_region="ap-southeast-2",
    )


@pytest.fixture
def store() -> MemoryStore:
    return MemoryStore()


@pytest.fixture
def client(settings: Settings, store: MemoryStore) -> TestClient:
    engine = MockEngine(settings, store)
    return TestClient(create_app(settings=settings, engine=engine))
