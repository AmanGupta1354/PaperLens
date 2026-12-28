"""The whole flow through the API, with a stand-in model."""

import pytest

from app.db import Database
from app.llm.providers import ProviderError
from tests.client import upload, wait
from tests.fakes import FakeProvider
from tests.sample_paper import build_scan


def test_upload_to_report(make_client, sample_pdf, tmp_path):
    provider = FakeProvider()
    client = make_client(provider)
    response = upload(client, sample_pdf.read_bytes(), "C:\\Users\\me\\flood paper.pdf")
    assert response.status_code == 202
    analysis_id = response.json()["id"]

    status = wait(client, analysis_id)
    assert status["status"] == "done" and status["filename"] == "flood paper.pdf"
    steps = {step["key"]: step for step in status["steps"]}
    assert len(steps) == 11 and all(step["status"] == "done" for step in steps.values())
    assert "1 dropped" in steps["verify"]["detail"]

    report = client.get(f"/report/{analysis_id}").json()
    assert report["title"].startswith("Forecasting street flooding")
    assert len(report["overview"]["dataset"]["evidence"]) == 1
    assert report["overview"]["limitations"]["found"] is False
    assert report["model"]["provider"] == "Fake"
    # The PDF is removed once the analysis ends.
    assert list((tmp_path / "data" / "uploads").iterdir()) == []


def test_reports_are_private_to_the_session(make_client, sample_pdf):
    client = make_client(FakeProvider())
    analysis_id = upload(client, sample_pdf.read_bytes()).json()["id"]
    wait(client, analysis_id)
    owner = dict(client.cookies)
    for cookies in ({}, {"paperlens_session": "someone-elses-session-token-0123456789"}, {"paperlens_session": ""}):
        client.cookies.clear()
        client.cookies.update(cookies)
        assert client.get(f"/status/{analysis_id}").status_code == 404
        assert client.get(f"/report/{analysis_id}").status_code == 404
    client.cookies.clear()
    client.cookies.update(owner)
    assert client.get(f"/report/{analysis_id}").status_code == 200


def test_session_cookie_is_protected(make_client, sample_pdf):
    header = upload(make_client(FakeProvider()), sample_pdf.read_bytes()).headers["set-cookie"].lower()
    assert "httponly" in header and "samesite=lax" in header


@pytest.mark.parametrize("content, status, code", [(b"hello " * 300, 422, "not_pdf"), (b"", 400, "empty")])
def test_bad_files_are_refused_and_removed(make_client, tmp_path, content, status, code):
    response = upload(make_client(FakeProvider()), content)
    assert response.status_code == status and response.json()["detail"]["code"] == code
    assert list((tmp_path / "data" / "uploads").iterdir()) == []


def test_scan_gets_a_clear_message(make_client, tmp_path):
    response = upload(make_client(FakeProvider()), build_scan(tmp_path / "scan.pdf").read_bytes())
    assert response.status_code == 422 and "OCR" in response.json()["detail"]["message"]


def test_missing_file(make_client):
    assert make_client(FakeProvider()).post("/analyze").json()["detail"]["code"] == "no_file"


def test_size_limit_with_and_without_declared_length(make_client):
    client = make_client(FakeProvider(), max_upload_mb=1)
    big = b"%PDF-1.7" + b"0" * (1024 * 1024 + 10)
    assert upload(client, big).status_code == 413  # just over: caught while saving

    def stream():
        yield b'--x\r\nContent-Disposition: form-data; name="file"; filename="a.pdf"\r\n\r\n%PDF-1.7'
        for _ in range(40):
            yield b"0" * 100_000

    response = client.post("/analyze", content=stream(), headers={"content-type": "multipart/form-data; boundary=x"})
    assert response.status_code == 413 and "1 MB" in response.json()["detail"]["message"]
    assert upload(client, big * 3).status_code == 413  # far over: refused from its header


def test_model_failure_is_shown(make_client, sample_pdf, tmp_path):
    client = make_client(FakeProvider(ProviderError("rejected the API key"), name="gemini"))
    status = wait(client, upload(client, sample_pdf.read_bytes()).json()["id"])
    assert status["status"] == "failed" and "Gemini rejected the API key" in status["error"]
    steps = {step["key"]: step["status"] for step in status["steps"]}
    assert steps["parse"] == "done" and steps["overview"] == "failed" and steps["verify"] == "pending" and steps["second_look"] == "pending"
    assert client.get(f"/report/{status['id']}").status_code == 409
    assert list((tmp_path / "data" / "uploads").iterdir()) == []


def test_unexpected_failure_hides_details(make_client, sample_pdf):
    client = make_client(FakeProvider(RuntimeError("secret path C:/x")))
    status = wait(client, upload(client, sample_pdf.read_bytes()).json()["id"])
    assert status["status"] == "failed" and "secret" not in status["error"]


def test_no_model_is_explained_before_uploading(make_client, sample_pdf):
    client = make_client()
    assert client.get("/config").json()["providers"] == []
    assert "Add an API key" in upload(client, sample_pdf.read_bytes()).json()["detail"]["message"]


def test_config_shows_limits_and_no_keys(make_client):
    client = make_client(FakeProvider(local=True), gemini_api_key="super-secret")
    response = client.get("/config")
    assert response.json() == {"max_upload_mb": 25, "max_pages": 60, "providers": [{"label": "Fake", "local": True}]}
    assert "super-secret" not in response.text


def test_restart_marks_unfinished_work_as_failed(make_client, tmp_path):
    Database(tmp_path / "data" / "paperlens.db").create_analysis(
        "stuck", session="s", source="upload", filename="a.pdf", page_count=1, steps=[("parse", "Reading")]
    )
    row = make_client(FakeProvider()).app.state.db.get_analysis("stuck", "s")
    assert row["status"] == "failed" and "restarted" in row["error"]


def test_two_backends_on_one_folder_are_explained(make_client):
    make_client(FakeProvider())
    with pytest.raises(RuntimeError, match="another PaperLens backend is probably running"):
        make_client(FakeProvider())
