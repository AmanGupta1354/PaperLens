"""Small helpers for tests that go through the API."""

import time


PASSWORD = "rain-gauge-forecast"


def sign_up(client, email="ada@example.com", password=PASSWORD):
    """Continue as a new person."""
    client.cookies.clear()
    response = client.post("/auth/sign-up", json={"email": email, "password": password})
    assert response.status_code == 201, response.text
    return response


def upload(client, content: bytes, name="paper.pdf"):
    return client.post("/analyze", files={"file": (name, content, "application/pdf")})


def wait(client, analysis_id):
    for _ in range(200):
        status = client.get(f"/status/{analysis_id}").json()
        if status["status"] in ("done", "failed"):
            return status
        time.sleep(0.05)
    raise AssertionError("The analysis never finished")
