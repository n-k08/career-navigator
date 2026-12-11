def test_auth_profile_and_refresh(client, account):
    headers = account["headers"]
    assert client.get("/api/profile").status_code == 401
    assert (
        client.post("/api/auth/login", json={"email": account["email"], "password": "incorrect"}).status_code
        == 401
    )
    login = client.post(
        "/api/auth/login", json={"email": account["email"], "password": "SafeTestPassword42!"}
    )
    assert login.status_code == 200
    old_cookie = client.cookies.get("refresh_token")
    assert client.post("/api/auth/refresh").status_code == 200
    new_cookie = client.cookies.get("refresh_token")
    assert old_cookie != new_cookie
    client.cookies.clear()
    client.cookies.set("refresh_token", old_cookie, path="/api/auth")
    assert client.post("/api/auth/refresh").status_code == 401
    profile = {
        "name": "Test Candidate",
        "headline": "Backend developer",
        "summary": "I build reliable APIs.",
        "skills": ["Python", "SQL"],
        "target_roles": ["Backend Developer"],
        "locations": ["Bengaluru"],
        "projects": ["Built a Python API with tests."],
        "experience_years": 1,
    }
    saved = client.put("/api/profile", headers=headers, json=profile)
    assert saved.status_code == 200, saved.text
    assert client.get("/api/profile", headers=headers).json()["target_roles"] == ["Backend Developer"]
    assert len(client.get("/api/skills", headers=headers).json()) == 2


def test_tenant_isolation_and_validation(client, account):
    other = client.post(
        "/api/auth/register",
        json={"name": "Other", "email": "other-tenant@example.com", "password": "SafeTestPassword42!"},
    ).json()
    second = {"Authorization": "Bearer " + other["access_token"]}
    assert client.get("/api/profile", headers=second).json()["name"] == "Other"
    assert client.get("/api/profile", headers=account["headers"]).json()["name"] == "Test Candidate"
    assert (
        client.put("/api/profile", headers=second, json={"name": "Other", "experience_years": -1}).status_code
        == 422
    )
    assert (
        client.post("/api/auth/register", json={"name": "x", "email": "bad", "password": "short"}).status_code
        == 422
    )


def test_no_cross_user_workflow_entity(client, account):
    result = client.post(
        "/api/agents/workflow",
        headers=account["headers"],
        json={"trigger": "resume_uploaded", "entity_id": "nonexistent"},
    )
    assert result.status_code == 404
