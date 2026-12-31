"""Accounts, passwords, emails and limits, all through the API."""

import re
import sqlite3
import time

import pytest

from app import reset_link
from app.accounts import Accounts, hash_token
from app.db import Database
from app.errors import ApiError
from app.llm.providers import ProviderError
from app.passwords import hash_password, is_right
from app.session import COOKIE, OLD_COOKIE
from app.throttle import Throttle
from tests.client import PASSWORD, sign_up, upload, wait
from tests.fake_arxiv import FakeArxiv
from tests.fakes import GOOD_OVERVIEW, FakeProvider, chat_reply
from tests.test_send_to_agent import pdf, send  # noqa: F401  (pdf is a fixture)

ADA = "ada@example.com"
STORMS = ("1,240 storms.", 1, "We use 1,240 storm events recorded in three cities between 2014 and 2022.")


def sign_in(client, email=ADA, password=PASSWORD, **options):
    return client.post("/auth/sign-in", json={"email": email, "password": password}, **options)


def me(client):
    return client.get("/auth/me").json()["user"]


def code(response):
    return response.status_code, response.json()["detail"]["code"]


@pytest.fixture
def client(make_client):
    return make_client(FakeProvider())


@pytest.fixture
def mailed(make_client, monkeypatch):
    """A client whose emails land in a list instead of a mailbox."""
    letters = []
    monkeypatch.setattr("app.mail.Mailer._queue", lambda self, to, subject, text: letters.append((to, subject, text)))
    client = make_client(FakeProvider(), signed_in=False, smtp_host="smtp.example.com", public_url="https://papers.example.com/")
    return client, letters


def token_in(letter):
    return re.search(r"https://papers\.example\.com/[a-z-]+#(\S+)", letter[2])[1]


# ---------- Signing up and in ----------


def test_sign_up_in_and_out(client):
    assert me(client) == {"email": ADA, "confirmed": True}
    stolen = client.cookies[COOKIE]
    assert client.post("/auth/sign-out").status_code == 204
    assert me(client) is None and COOKIE not in client.cookies
    client.cookies.set(COOKIE, stolen)  # signing out also ends it on the server
    assert me(client) is None
    client.cookies.clear()
    assert sign_in(client, "  ADA@Example.com ").json() == {"user": {"email": ADA, "confirmed": True}}
    assert client.get("/papers").status_code == 200


def test_cookie_is_protected(client):
    header = sign_in(client).headers["set-cookie"].lower()
    assert "httponly" in header and "samesite=lax" in header and "secure" not in header
    header = sign_in(client, headers={"x-forwarded-proto": "https"}).headers["set-cookie"].lower()
    assert "; secure" in header


def test_neither_password_nor_cookie_is_stored(client, tmp_path):
    token = client.cookies[COOKIE]
    content = b"".join(path.read_bytes() for path in (tmp_path / "data").glob("paperlens.db*"))
    assert PASSWORD.encode() not in content and token.encode() not in content and hash_token(token).encode() in content


def test_wrong_password_and_unknown_email_look_the_same(client):
    wrong, unknown = sign_in(client, password="not-the-password"), sign_in(client, "nobody@example.com")
    assert wrong.status_code == unknown.status_code == 401 and wrong.json() == unknown.json()


@pytest.mark.parametrize("email, password, expected", [
    ("ada", PASSWORD, "bad_email"), ("ada@example", PASSWORD, "bad_email"), ("a@b.com\nBcc: c@d.com", PASSWORD, "bad_email"),
    ("new@example.com", "short", "weak_password"), ("new@example.com", "x" * 201, "weak_password"),
    ("new@example.com", "Password123", "weak_password"), ("new@example.com", "aaaaaaaaaaaa", "weak_password"),
    ("new@example.com", "NEW@example.com", "weak_password"),
])
def test_bad_sign_ups_are_explained(client, email, password, expected):
    assert code(client.post("/auth/sign-up", json={"email": email, "password": password})) == (422, expected)


def test_one_account_per_email(client):
    assert code(client.post("/auth/sign-up", json={"email": "ADA@example.com", "password": PASSWORD})) == (409, "email_taken")


def test_sign_ups_can_be_closed(make_client):
    client = make_client(FakeProvider(), signed_in=False, allow_sign_ups=False)
    assert client.get("/config").json()["sign_ups"] is False
    assert code(client.post("/auth/sign-up", json={"email": ADA, "password": PASSWORD})) == (403, "sign_ups_closed")


def test_sign_ins_expire(client):
    accounts = client.app.state.accounts
    with accounts._db.connect() as db:
        db.execute("UPDATE sign_ins SET expires_at = ?", (time.time() + 60,))
    assert me(client) is not None  # a visit extends it
    with accounts._db.connect() as db:
        assert db.execute("SELECT expires_at FROM sign_ins").fetchone()[0] > time.time() + 29 * 86400
        db.execute("UPDATE sign_ins SET expires_at = ?", (time.time() - 1,))
    assert me(client) is None and client.get("/papers").status_code == 401


# ---------- Protection ----------


def test_everything_is_private_unless_listed(client):
    client.cookies.clear()
    for route in client.app.routes:
        for method in getattr(route, "methods", ()):
            path = re.sub(r"\{\w+\}", "x", route.path)
            if path != "/config" and not path.startswith("/auth/"):
                assert code(client.request(method, path)) == (401, "signed_out"), (method, path)
    for path in ("/docs", "/openapi.json", "/redoc"):
        assert client.get(path).status_code == 401


def test_other_sites_cant_act_for_someone(client):
    for site in ("cross-site", "same-site"):
        assert code(client.post("/auth/sign-out", headers={"sec-fetch-site": site})) == (403, "other_site")
    assert me(client) is not None
    assert client.post("/auth/sign-out", headers={"sec-fetch-site": "same-origin"}).status_code == 204


def test_answers_are_never_cached(client):
    assert client.get("/papers").headers["cache-control"] == "no-store"
    client.cookies.clear()
    assert client.get("/papers").headers["cache-control"] == "no-store"


def test_strangers_are_refused_before_their_upload_is_read(client, tmp_path):
    client.cookies.clear()
    read = []

    def body():
        for _ in range(50):
            read.append(1)
            yield b"0" * 100_000

    response = client.post("/analyze", content=body(), headers={"content-type": "multipart/form-data; boundary=x"})
    assert response.status_code == 401 and not (tmp_path / "data" / "uploads").exists()


def test_long_requests_are_refused(client):
    assert client.post("/auth/sign-in", json={"email": ADA, "password": "x" * 70_000}).status_code == 413


def test_guessing_is_slowed_down(client):
    for _ in range(10):
        assert sign_in(client, password="wrong-password").status_code == 401
    blocked = sign_in(client)  # even the right password has to wait
    assert code(blocked) == (429, "too_many_tries") and "minutes" in blocked.json()["detail"]["message"]
    assert sign_in(client, headers={"x-forwarded-for": "203.0.113.9"}).status_code == 200  # the owner, somewhere else


def test_guessing_many_accounts_is_slowed_down(client):
    answers = [sign_in(client, f"user{number}@example.com").status_code for number in range(51)]
    assert answers == [401] * 50 + [429]


def test_right_passwords_dont_count_as_tries(client):
    assert {sign_in(client).status_code for _ in range(15)} == {200}


def test_sign_up_floods_are_slowed_down(client):
    answers = [
        client.post("/auth/sign-up", json={"email": f"user{number}@example.com", "password": PASSWORD}).status_code for number in range(10)
    ]
    assert answers == [201] * 9 + [429]  # the fixture's own account is the tenth


def test_throttle_forgets_after_a_while(monkeypatch):
    clock = [1000.0]
    monkeypatch.setattr("app.throttle.time.monotonic", lambda: clock[0])
    throttle = Throttle(2, 60)
    throttle.take("a"), throttle.take("a"), throttle.take("b")
    with pytest.raises(ApiError, match="Wait a minute"):
        throttle.take("a")
    clock[0] += 61
    throttle.take("a")


def test_password_checks():
    stored = hash_password(PASSWORD)
    assert stored.startswith("$argon2id$") and is_right(PASSWORD, stored)
    assert not is_right("wrong", stored) and not is_right("nobody has this password", None) and not is_right(PASSWORD, "broken")


# ---------- Changing and resetting passwords ----------


def test_changing_the_password_signs_out_other_places(client):
    elsewhere = client.cookies[COOKIE]
    client.cookies.clear()
    sign_in(client)
    here = client.cookies[COOKIE]
    body = {"current": "wrong-password", "new": "a-much-newer-one"}
    assert code(client.post("/auth/password", json=body)) == (403, "wrong_password")
    assert client.post("/auth/password", json={**body, "current": PASSWORD}).status_code == 200
    assert me(client) is not None
    client.cookies.clear()
    client.cookies.set(COOKIE, elsewhere)
    assert me(client) is None and here != elsewhere
    client.cookies.clear()
    assert sign_in(client).status_code == 401 and sign_in(client, password="a-much-newer-one").status_code == 200


def test_forgotten_password(mailed):
    client, letters = mailed
    sign_up(client)
    letters.clear()
    known, unknown = (client.post("/auth/forgot", json={"email": email}) for email in (ADA, "nobody@example.com"))
    assert known.status_code == unknown.status_code == 202 and known.json() == unknown.json()
    assert [letter[0] for letter in letters] == [ADA] and "/reset-password#" in letters[0][2]

    token = token_in(letters[0])
    assert code(client.post("/auth/reset", json={"token": token, "password": "short"})) == (422, "weak_password")
    assert client.post("/auth/reset", json={"token": token, "password": "a-much-newer-one"}).status_code == 200
    assert code(client.post("/auth/reset", json={"token": token, "password": "another-new-one"})) == (410, "old_link")
    assert me(client) is None  # signed out everywhere
    assert sign_in(client, password="a-much-newer-one").json()["user"]["confirmed"] is True  # the link proved the address


def test_links_expire_and_only_work_for_their_purpose(mailed):
    client, letters = mailed
    sign_up(client)
    confirm = token_in(letters[0])
    assert client.post("/auth/reset", json={"token": confirm, "password": "a-much-newer-one"}).status_code == 410
    with client.app.state.db.connect() as db:
        db.execute("UPDATE links SET expires_at = 0")
    assert code(client.post("/auth/confirm", json={"token": confirm})) == (410, "old_link")


def test_reset_mails_are_limited(mailed):
    client, letters = mailed
    sign_up(client)
    letters.clear()
    answers = [client.post("/auth/forgot", json={"email": ADA}).status_code for _ in range(4)]
    assert answers == [202, 202, 202, 429] and len(letters) == 3


def test_forgotten_password_without_email(client, tmp_path, monkeypatch, capsys):
    assert code(client.post("/auth/forgot", json={"email": ADA})) == (503, "no_mail")
    monkeypatch.setattr(reset_link, "get_settings", lambda: client.app.state.settings)
    assert reset_link.main("nobody@example.com") == 1 and reset_link.main(" ADA@example.com") == 0
    token = re.search(r"http://localhost:8080/reset-password#(\S+)", capsys.readouterr().out)[1]
    assert client.post("/auth/reset", json={"token": token, "password": "a-much-newer-one"}).status_code == 200
    assert sign_in(client, password="a-much-newer-one").status_code == 200


# ---------- Confirming the email ----------


def test_the_email_has_to_be_confirmed_first(mailed):
    client, letters = mailed
    assert sign_up(client).json()["user"] == {"email": ADA, "confirmed": False}
    assert code(client.get("/papers")) == (403, "unconfirmed") and code(client.post("/analyze")) == (403, "unconfirmed")
    assert client.post("/auth/resend").json() == {"confirmed": False} and len(letters) == 2
    assert client.post("/auth/confirm", json={"token": token_in(letters[0])}).status_code == 410  # replaced by the newer one
    cookie = client.cookies[COOKIE]
    client.cookies.clear()  # opened in another browser
    assert client.post("/auth/confirm", json={"token": token_in(letters[1])}).status_code == 200
    client.cookies.set(COOKIE, cookie)
    assert me(client)["confirmed"] is True and client.get("/papers").status_code == 200
    assert client.post("/auth/resend").json() == {"confirmed": True} and len(letters) == 2


def test_emails_are_sent_safely(monkeypatch, make_client, caplog):
    sent = []

    class Server:
        def __init__(self, host, port, timeout):
            sent.append(("open", host, port))

        def __enter__(self):
            return self

        def __exit__(self, *error):
            return False

        def starttls(self, context):
            sent.append(("tls", context.verify_mode.name))

        def login(self, user, password):
            sent.append(("login", user))

        def send_message(self, message):
            assert message["Date"] and message["Message-ID"].endswith("@example.com>")
            sent.append((message["From"], message["To"], message["Subject"]))

    monkeypatch.setattr("app.mail.smtplib.SMTP", Server)
    values = {"smtp_host": "smtp.example.com", "smtp_user": "me@example.com", "smtp_password": "hidden"}
    client = make_client(FakeProvider(), **values)
    client.app.state.mailer._pool.shutdown(wait=True)
    assert sent == [
        ("open", "smtp.example.com", 587), ("tls", "CERT_REQUIRED"), ("login", "me@example.com"),
        ("me@example.com", ADA, "Confirm your email address"),
    ]
    monkeypatch.setattr(Server, "starttls", lambda self, context: (_ for _ in ()).throw(OSError("no route")))
    client.app.state.mailer._send(ADA, "Subject", "https://x/#secret-token")
    assert "couldn't be sent" in caplog.text and ADA not in caplog.text and "secret-token" not in caplog.text


# ---------- Papers of a person ----------


def test_the_list_of_papers(client, sample_pdf):
    first, second = (upload(client, sample_pdf.read_bytes(), name).json()["id"] for name in ("one.pdf", "two.pdf"))
    wait(client, first), wait(client, second)
    body = client.get("/papers").json()
    assert [paper["filename"] for paper in body["papers"]] == ["two.pdf", "one.pdf"]
    assert body["today"] == {"used": 2, "limit": 10}
    paper = body["papers"][0]
    issues = client.get(f"/report/{second}").json()["review"]["issues"]
    assert paper["status"] == "done" and paper["issues"] == len(issues) and paper["title"].startswith("Forecasting")
    assert set(paper) == {"id", "title", "filename", "source", "status", "page_count", "added_at", "issues"}
    sign_up(client, "someone.else@example.com")
    assert client.get("/papers").json() == {"papers": [], "today": {"used": 0, "limit": 10}}


def test_deleting_an_upload(client, sample_pdf):
    analysis_id = upload(client, sample_pdf.read_bytes()).json()["id"]
    wait(client, analysis_id)
    owner = dict(client.cookies)
    assert client.app.state.store._count(analysis_id) > 0
    sign_up(client, "someone.else@example.com")
    assert client.delete(f"/papers/{analysis_id}").status_code == 404
    client.cookies.clear()
    client.cookies.update(owner)
    assert client.delete(f"/papers/{analysis_id}").status_code == 204
    assert client.get(f"/report/{analysis_id}").status_code == 404 and client.get("/papers").json()["papers"] == []
    assert client.app.state.store._count(analysis_id) == 0


def test_a_running_upload_cant_be_deleted(client):
    user_id = client.app.state.accounts.by_email(ADA)["id"]
    client.app.state.db.create_analysis("busy", owner=user_id, source="upload", filename="a.pdf", page_count=1, steps=[])
    assert code(client.delete("/papers/busy")) == (409, "still_running")


def test_removing_a_shared_report_keeps_it_for_others(make_client, pdf):  # noqa: F811
    client = make_client(FakeProvider(), arxiv=FakeArxiv(None, pdf).client)
    analysis_id = send(client).json()["id"]
    wait(client, analysis_id)
    ada = dict(client.cookies)
    sign_up(client, "someone.else@example.com")
    assert send(client).json()["id"] == analysis_id
    assert client.get("/papers").json()["today"]["used"] == 0  # a report that exists already is free
    assert client.delete(f"/papers/{analysis_id}").status_code == 204 and client.get("/papers").json()["papers"] == []
    client.cookies.clear()
    client.cookies.update(ada)
    assert [paper["id"] for paper in client.get("/papers").json()["papers"]] == [analysis_id]
    assert client.get(f"/report/{analysis_id}").status_code == 200


def test_deleting_the_account(client, sample_pdf):
    analysis_id = upload(client, sample_pdf.read_bytes()).json()["id"]
    wait(client, analysis_id)
    assert code(client.post("/auth/delete", json={"password": "wrong-password"})) == (403, "wrong_password")
    assert client.post("/auth/delete", json={"password": PASSWORD}).status_code == 204
    assert me(client) is None and sign_in(client).status_code == 401
    with client.app.state.db.connect() as db:
        for table in ("users", "sign_ins", "analyses", "steps", "chats", "library", "usage", "links"):
            assert db.execute(f"SELECT count(*) FROM {table}").fetchone()[0] == 0, table
    assert client.app.state.store._count(analysis_id) == 0


# ---------- Daily limits ----------


def test_daily_paper_limit(make_client, sample_pdf):
    client = make_client(FakeProvider(), daily_papers=2)
    assert upload(client, b"not a pdf " * 200).status_code == 422  # refused files are free
    for _ in range(2):
        assert upload(client, sample_pdf.read_bytes()).status_code == 202
    blocked = upload(client, sample_pdf.read_bytes())
    assert code(blocked) == (429, "daily_limit") and "2 new papers" in blocked.json()["detail"]["message"]
    assert len(client.get("/papers").json()["papers"]) == 2
    with client.app.state.db.connect() as db:
        db.execute("UPDATE usage SET day = '2020-01-01'")
    assert upload(client, sample_pdf.read_bytes()).status_code == 202  # a new day


def test_daily_question_limit(make_client, sample_pdf):
    provider = FakeProvider(GOOD_OVERVIEW, ProviderError("is over its rate limit"), chat_reply(STORMS))
    client = make_client(provider, daily_questions=1)
    analysis_id = upload(client, sample_pdf.read_bytes()).json()["id"]
    wait(client, analysis_id)
    answers = [client.post(f"/chat/{analysis_id}", json={"question": "How many storms?"}).status_code for _ in range(4)]
    assert 429 in answers and answers.count(200) == 1  # a question without an answer is free


def test_no_limit(tmp_path):
    accounts = Accounts(Database(tmp_path / "a.db"))
    user = accounts.add(ADA, "x", True)
    assert all(accounts.spend(user["id"], "papers", 0) for _ in range(30)) and accounts.used(user["id"], "papers") == 30


# ---------- Papers from before accounts existed ----------


def test_old_papers_move_into_the_account(make_client, tmp_path):
    old_cookie = "an-anonymous-session-token-0123456789abcdef"
    (tmp_path / "data").mkdir()
    with sqlite3.connect(tmp_path / "data" / "paperlens.db") as old:
        old.execute("""CREATE TABLE analyses (id TEXT PRIMARY KEY, session TEXT, source TEXT NOT NULL, filename TEXT NOT NULL, title TEXT,
            page_count INTEGER NOT NULL, status TEXT NOT NULL, error TEXT, paper_json TEXT, report_json TEXT, created_at TEXT NOT NULL)""")
        old.execute("""CREATE TABLE chats (id INTEGER PRIMARY KEY, analysis_id TEXT NOT NULL REFERENCES analyses(id) ON DELETE CASCADE,
            session TEXT NOT NULL, question TEXT NOT NULL, answer_json TEXT NOT NULL, created_at TEXT NOT NULL)""")
        old.execute("CREATE INDEX chats_by_analysis ON chats (analysis_id, session)")
        for name, owner in (("mine", hash_token(old_cookie)), ("theirs", hash_token("someone else"))):
            old.execute("INSERT INTO analyses VALUES (?, ?, 'upload', 'a.pdf', 'T', 3, 'done', NULL, '{}', '{}', '2026-12-01')", (name, owner))
            old.execute("INSERT INTO chats (analysis_id, session, question, answer_json, created_at) VALUES (?, ?, 'Q', '{}', '2026')", (name, owner))
    old.close()
    client = make_client(FakeProvider(), signed_in=False)
    client.cookies.set(OLD_COOKIE, old_cookie)
    assert client.get("/report/mine").status_code == 401  # the old cookie alone opens nothing any more
    response = client.post("/auth/sign-up", json={"email": ADA, "password": PASSWORD})
    assert response.status_code == 201 and f'{OLD_COOKIE}=""' in response.headers["set-cookie"]
    assert [paper["id"] for paper in client.get("/papers").json()["papers"]] == ["mine"]
    assert client.get("/report/mine").status_code == 200 and len(client.get("/chat/mine").json()["messages"]) == 1
    assert client.get("/report/theirs").status_code == 404
