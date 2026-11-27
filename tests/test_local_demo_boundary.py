import pytest
from fastapi.testclient import TestClient

from backend.app import create_app


@pytest.mark.parametrize(("enabled", "peer", "headers", "status"), [
    (False, "127.0.0.1", {}, 403),
    (True, "192.0.2.10", {}, 403),
    (True, "127.0.0.1", {"Host": "bank.example"}, 403),
    (True, "127.0.0.1", {"Origin": "https://bank.example"}, 403),
    (True, "127.0.0.1", {"Origin": "http://127.0.0.1:4000"}, 403),
    (True, "127.0.0.1", {"Forwarded": "for=192.0.2.10"}, 403),
    (True, "127.0.0.1", {"X-Forwarded-For": "192.0.2.10"}, 403),
    (True, "127.0.0.1", {"Origin": "http://127.0.0.1"}, 200),
    (True, "::1", {"Host": "[::1]:4173"}, 200),
])
def test_demo_login_boundary(tmp_path, enabled, peer, headers, status):
    app = create_app(str(tmp_path / "bank.sqlite"), local_demo=enabled)
    with TestClient(app, base_url="http://127.0.0.1", client=(peer, 50000)) as client:
        response = client.post("/api/login", headers=headers,
                               json={"role": "admin", "password": "demo-bank"})
        assert response.status_code == status
        assert ("token" in response.json()) == (status == 200)
        assert response.headers["cache-control"] == "no-store"


def test_demo_api_rejects_existing_session_when_demo_disabled(tmp_path):
    path = str(tmp_path / "bank.sqlite")
    transport = {"base_url": "http://127.0.0.1", "client": ("127.0.0.1", 50000)}
    with TestClient(create_app(path, local_demo=True), **transport) as client:
        token = client.post("/api/login", json={"role": "personal", "password": "demo-bank"}).json()["token"]
    with TestClient(create_app(path), **transport) as client:
        response = client.post("/api/ai-status", json={}, headers={"Authorization": f"Bearer {token}"})
        assert response.status_code == 403


def test_logout_revokes_only_current_session(tmp_path):
    path = str(tmp_path / "bank.sqlite")
    transport = {"base_url": "http://127.0.0.1", "client": ("127.0.0.1", 50000)}
    credentials = {"role": "personal", "password": "demo-bank"}
    with TestClient(create_app(path, local_demo=True), **transport) as client:
        first, second = [
            {"Authorization": f"Bearer {client.post('/api/login', json=credentials).json()['token']}"}
            for _ in range(2)
        ]
        assert client.post("/api/logout", json={}).status_code == 401
        for _ in range(2):
            response = client.post("/api/logout", json={}, headers=first)
            assert response.json() == {"loggedOut": True}
            assert response.headers["cache-control"] == "no-store"
    with TestClient(create_app(path, local_demo=True), **transport) as client:
        for operation in ("state", "ai-status"):
            assert client.post(f"/api/{operation}", json={}, headers=first).status_code == 401
            assert client.post(f"/api/{operation}", json={}, headers=second).status_code == 200
