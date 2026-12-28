"""Small helpers for tests that go through the API."""

import time


def upload(client, content: bytes, name="paper.pdf"):
    return client.post("/analyze", files={"file": (name, content, "application/pdf")})


def wait(client, analysis_id):
    for _ in range(200):
        status = client.get(f"/status/{analysis_id}").json()
        if status["status"] in ("done", "failed"):
            return status
        time.sleep(0.05)
    raise AssertionError("The analysis never finished")
