from fastapi.testclient import TestClient

from app.core.auth import get_current_user
from app.core.config import get_settings
from app.core.database import get_session
from app.main import app


def test_auth_and_health_can_start_without_postgres(monkeypatch):
    monkeypatch.delitem(app.dependency_overrides, get_session)
    monkeypatch.delitem(app.dependency_overrides, get_current_user)
    monkeypatch.setattr(get_settings(), "database_url", "postgresql://user:[YOUR_DB_PASSWORD]@localhost/db")
    with TestClient(app) as client:
        assert client.get("/api/v1/health").status_code == 200
        response = client.get("/api/v1/meetings")
        assert response.status_code == 503
        assert "YOUR_DB_PASSWORD" not in response.text
