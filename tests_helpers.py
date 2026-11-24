"""Shared API helpers for deterministic tests; no model outputs are synthesized here."""
def login(client, role="personal", username=None):
    response = client.post("/api/login", json={"role": role, "password": "demo-bank", "username": username})
    assert response.status_code == 200, response.text
    return response.json()["token"]


def post(client, token, path, data=None, key=None):
    headers = {"Authorization": "Bearer " + token}
    if key:
        headers["Idempotency-Key"] = key
    return client.post("/api/" + path, json=data or {}, headers=headers)


def ok(client, token, path, data=None, key=None):
    response = post(client, token, path, data, key)
    assert response.status_code == 200, response.text
    return response.json()
