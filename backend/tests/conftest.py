import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app
from tests.client import sign_up
from tests.fakes import FakeEmbedder
from tests.sample_paper import build_paper


@pytest.fixture(scope="session")
def sample_pdf(tmp_path_factory):
    return build_paper(tmp_path_factory.mktemp("papers") / "sample.pdf")


@pytest.fixture
def make_client(tmp_path):
    opened = []

    def make(*providers, embedder=None, arxiv=None, signed_in=True, comes_from="172.18.0.1", **values):
        settings = Settings(_env_file=None, data_dir=tmp_path / "data", **values)
        app = create_app(settings, list(providers), embedder or FakeEmbedder(), arxiv)
        client = TestClient(app, client=(comes_from, 50000))
        client.__enter__()
        opened.append(client)
        if signed_in:
            sign_up(client)
        return client

    yield make
    for client in opened:
        client.__exit__(None, None, None)
