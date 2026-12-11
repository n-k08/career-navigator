import os
import tempfile
import uuid

os.environ["DATA_DIR"] = tempfile.mkdtemp(prefix="careerpilot-test-")
os.environ["DATABASE_URL"] = "sqlite:///" + os.environ["DATA_DIR"].replace("\\", "/") + "/test.db"
os.environ["SECRET_KEY"] = "test-only-secret-key-at-least-32-characters"
os.environ["LLM_PROVIDER"] = "local"
os.environ["EMBEDDING_MODEL"] = ""

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.main import _requests, app  # noqa: E402


@pytest.fixture(scope="session")
def client():
    with TestClient(app) as c:
        yield c


@pytest.fixture
def account(client):
    _requests.clear()
    email = f"{uuid.uuid4().hex}@example.com"
    result = client.post(
        "/api/auth/register",
        json={"name": "Test Candidate", "email": email, "password": "SafeTestPassword42!"},
    )
    assert result.status_code == 201, result.text
    return {
        "email": email,
        "headers": {"Authorization": "Bearer " + result.json()["access_token"]},
        "user": result.json()["user"],
    }
