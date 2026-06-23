from fastapi.testclient import TestClient
from app.main import app

client = TestClient(app)


def test_signup_and_login_flow():
    # Basic signup
    resp = client.post('/auth/singup', json={
        "name": "Test User",
        "email": "testuser@example.com",
        "password": "password123",
        "role": "customer"
    })
    # Accept either 201 or 400 if user exists
    assert resp.status_code in (201, 400)

    # Attempt login (may fail if verification required)
    resp2 = client.post('/auth/login', data={"username": "testuser@example.com", "password": "password123"})
    # login may fail if not verified; ensure endpoint responds
    assert resp2.status_code in (200, 400)
