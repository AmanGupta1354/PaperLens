"""The website and the API in one process, as in the Docker image."""

import pytest

from tests.client import PASSWORD

WRONG = {"email": "ada@example.com", "password": "not-the-password"}


@pytest.fixture
def site(make_client, tmp_path):
    folder = tmp_path / "web"
    (folder / "assets").mkdir(parents=True)
    (folder / "index.html").write_text("<title>PaperLens</title>" + " " * 600)
    (folder / "theme.js").write_text("theme()")
    (folder / "assets" / "index-abc.js").write_text("app();" * 200)
    (tmp_path / "secret.txt").write_text("private")
    return lambda **options: make_client(signed_in=False, web_dir=folder, **options)


def join(client):
    return client.post("/api/auth/sign-up", json={"email": "ada@example.com", "password": PASSWORD})


@pytest.mark.parametrize("path", ["/", "/papers", "/report/abc", "/sign-in", "/config", "/api", "/nothing/here"])
def test_every_page_address_opens_the_website(site, path):
    response = site().get(path)
    assert response.status_code == 200 and "<title>PaperLens" in response.text
    assert response.headers["cache-control"] == "no-cache"


def test_files_are_cached_and_compressed(site):
    client = site()
    response = client.get("/assets/index-abc.js")
    assert response.text.startswith("app();") and response.headers["content-encoding"] == "gzip"
    assert "max-age=31536000" in response.headers["cache-control"]
    assert client.get("/theme.js").text == "theme()"
    assert client.get("/theme.js").headers["cache-control"] == "no-cache"


def test_a_missing_asset_is_not_the_website(site):
    response = site().get("/assets/old-build.js")
    assert response.status_code == 404 and "PaperLens" not in response.text
    assert "cache-control" not in response.headers  # nobody may remember this for a year


def test_only_reading_works_on_pages(site):
    assert site().post("/papers").status_code == 405


@pytest.mark.parametrize("path", ["/../secret.txt", "/%2e%2e/secret.txt", "/assets/..%2f..%2fsecret.txt", "/..%5csecret.txt"])
def test_files_outside_the_website_stay_private(site, path):
    assert "private" not in site().get(path).text


def test_the_api_answers_under_api(site):
    client = site()
    assert client.get("/api/config").json()["max_pages"] == 60
    assert client.get("/api/papers").status_code == 401
    assert join(client).status_code == 201
    response = client.get("/api/papers")
    assert response.status_code == 200 and response.headers["cache-control"] == "no-store"
    assert client.get("/api/nothing").status_code == 404
    assert client.post("/api/analyze", content=b"x", headers={"content-length": str(10**9)}).status_code == 413


def test_another_site_cannot_act_for_someone(site):
    client = site()
    join(client)
    assert client.post("/api/auth/sign-out", headers={"sec-fetch-site": "cross-site"}).status_code == 403


@pytest.mark.parametrize("path", ["/", "/assets/index-abc.js", "/assets/none.js", "/api/config", "/api/papers"])
def test_every_answer_has_the_security_headers(site, path):
    headers = site().get(path).headers
    assert "frame-ancestors 'none'" in headers["content-security-policy"]
    assert headers["x-content-type-options"] == "nosniff" and headers["referrer-policy"] == "same-origin"
    assert "strict-transport-security" not in headers


def test_https_is_recognised_behind_a_proxy(site):
    client = site()
    assert "max-age" in client.get("/", headers={"x-forwarded-proto": "https"}).headers["strict-transport-security"]


def attempts(client, headers):
    """Try wrong passwords, each time with other headers, until PaperLens slows down."""
    return [client.post("/api/auth/sign-in", json=WRONG, headers=headers(n)).status_code for n in range(40)]


def test_visitors_behind_a_proxy_are_told_apart(site):
    client = site()
    join(client)
    assert 429 in attempts(client, lambda n: {"x-forwarded-for": "203.0.113.5"})
    right = {"email": "ada@example.com", "password": PASSWORD}
    assert client.post("/api/auth/sign-in", json=right, headers={"x-forwarded-for": "203.0.113.9"}).status_code == 200


@pytest.mark.parametrize(
    "comes_from, header",
    [("198.51.100.7", "x-forwarded-for"), ("198.51.100.7", "x-real-ip"), ("172.18.0.1", "x-real-ip")],
)
def test_a_made_up_address_does_not_help(site, comes_from, header):
    client = site(comes_from=comes_from)
    join(client)
    assert 429 in attempts(client, lambda n: {header: f"203.0.113.{n}"})


def test_an_address_added_by_the_visitor_is_ignored(site):
    client = site()
    join(client)
    # A real proxy adds the visitor's address at the end. What the visitor wrote comes before it.
    assert 429 in attempts(client, lambda n: {"x-forwarded-for": f"203.0.113.{n}, 198.51.100.7"})
