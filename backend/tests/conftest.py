"""Pytest fixtures providing an isolated SQLite database seeded with real dataset records."""

import os
import sys
import tempfile
from pathlib import Path

import pytest

BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))

# Create a temporary SQLite DB for tests BEFORE importing app modules.
_TEST_DB_FILE = Path(tempfile.gettempdir()) / "twiggy_genie_pytest.db"
if _TEST_DB_FILE.exists():
    try:
        _TEST_DB_FILE.unlink()
    except OSError:
        pass

os.environ["DATABASE_URL"] = f"sqlite:///{_TEST_DB_FILE.as_posix()}"
os.environ["JWT_SECRET"] = "test-secret-key-for-automated-pytest-suite-only"
os.environ["GEMINI_API_KEY"] = ""
os.environ["ENABLE_EVAL_TOKEN_ENDPOINT"] = "true"

from fastapi.testclient import TestClient

from app.core.database import Base, SessionLocal, engine
from app.main import app
from scripts.seed_db import seed_database


@pytest.fixture(scope="session", autouse=True)
def setup_test_database():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    seed_database()
    yield
    engine.dispose()
    if _TEST_DB_FILE.exists():
        try:
            _TEST_DB_FILE.unlink()
        except OSError:
            pass


@pytest.fixture()
def db_session():
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture(scope="session")
def client(setup_test_database):
    with TestClient(app) as test_client:
        yield test_client
