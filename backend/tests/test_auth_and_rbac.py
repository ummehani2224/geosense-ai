from fastapi.testclient import TestClient


def test_health_and_readiness(client: TestClient) -> None:
    health = client.get("/api/v1/system/health")
    assert health.status_code == 200
    assert health.json()["status"] == "ok"

    ready = client.get("/api/v1/system/readiness")
    assert ready.status_code == 200
    assert ready.json()["ready"] is True
    assert ready.json()["database"]["connected"] is True


def test_register_login_refresh_logout_flow(client: TestClient) -> None:
    reg = client.post(
        "/api/v1/auth/register",
        json={
            "name": "Test Scientist",
            "email": "scientist@example.org",
            "password": "StrongPassword#2026",
            "role": "administrator",  # should be downgraded to viewer because users already exist
        },
    )
    assert reg.status_code == 201, reg.text
    body = reg.json()
    assert body["user"]["role"] == "viewer"
    access = body["access_token"]
    refresh = body["refresh_token"]

    me = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {access}"})
    assert me.status_code == 200
    assert me.json()["email"] == "scientist@example.org"

    refreshed = client.post("/api/v1/auth/refresh", json={"refresh_token": refresh})
    assert refreshed.status_code == 200
    new_access = refreshed.json()["access_token"]

    # Reusing old refresh token must fail
    reused = client.post("/api/v1/auth/refresh", json={"refresh_token": refresh})
    assert reused.status_code == 401

    out = client.post("/api/v1/auth/logout", headers={"Authorization": f"Bearer {new_access}"})
    assert out.status_code == 200

    after_logout = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {new_access}"})
    assert after_logout.status_code == 401


def test_rbac_enforcement(client: TestClient, auth_headers: dict[str, dict[str, str]]) -> None:
    # Viewer cannot list all users or start training jobs
    r_users = client.get("/api/v1/system/users", headers=auth_headers["viewer"])
    assert r_users.status_code == 403

    r_train = client.post(
        "/api/v1/training/jobs",
        json={"city_id": 1},
        headers=auth_headers["viewer"],
    )
    assert r_train.status_code == 403

    # Admin can list users and flush cache
    admin_users = client.get("/api/v1/system/users", headers=auth_headers["admin"])
    assert admin_users.status_code == 200
    assert len(admin_users.json()) >= 4

    flush = client.post("/api/v1/system/cache/flush", headers=auth_headers["admin"])
    assert flush.status_code == 200
