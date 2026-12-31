"""PaperLens API. Start it with: uvicorn app.main:app --reload"""

import logging
import threading
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from uvicorn.middleware.proxy_headers import ProxyHeadersMiddleware

from .accounts import Accounts
from .agent.chat import build_chat_graph
from .agent.runner import Runner
from .config import Settings, get_settings
from .db import Database
from .errors import ApiError
from .gate import Gate
from .limits import BodyLimit
from .llm.client import LLMClient
from .llm.providers import Provider, build_providers
from .mail import Mailer
from .papers.arxiv import ArxivClient, ArxivPaper
from .papers.intake import check_pdf
from .retrieval.embeddings import Embedder, LocalEmbedder
from .retrieval.store import PassageStore, connect
from .routes import accounts, analyses, chat
from .site import PRIVATE_NETWORKS, Site
from .throttle import Throttles

# Someone is waiting for a chat answer, so move to the next provider instead of queueing.
CHAT_MAX_WAIT = 3

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
# These log every request address; the app's own log is enough.
for noisy in ("httpx", "httpx2", "sentence_transformers"):
    logging.getLogger(noisy).setLevel(logging.WARNING)


def create_app(
    settings: Settings | None = None, providers: list[Provider] | None = None, embedder: Embedder | None = None,
    arxiv: ArxivClient | None = None,
) -> FastAPI:
    settings = settings or get_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        db = Database(settings.data_path / "paperlens.db")
        db.fail_unfinished("The server restarted during this analysis. Start it again.")
        for leftover in settings.upload_path.glob("*.pdf"):
            leftover.unlink(missing_ok=True)

        def client(first: str = "", **options) -> LLMClient:
            return LLMClient(build_providers(settings, first=first) if providers is None else providers, **options)

        llm = client()
        app.state.settings, app.state.db, app.state.llm = settings, db, llm
        app.state.accounts, app.state.throttles, app.state.mailer = Accounts(db), Throttles(), Mailer(settings)
        app.state.arxiv = arxiv or ArxivClient()

        def fetch(paper: ArxivPaper, path: Path) -> int:
            app.state.arxiv.download(paper, path, settings.max_upload_mb)
            return check_pdf(path, settings.max_pages)

        model = embedder or LocalEmbedder(settings.embedding_model)
        qdrant = connect(settings.qdrant_url, settings.data_path / "qdrant")
        store = app.state.store = PassageStore(qdrant, model, on_server=bool(settings.qdrant_url))
        # The second look goes to the chat providers, so a different model judges what the reviewer wrote.
        app.state.runner = Runner(
            db, llm, store, reviewer=client(settings.review_providers), editor=client(settings.chat_providers), fetch=fetch
        )
        app.state.chat = build_chat_graph(store, quick=client(settings.chat_providers, max_wait=CHAT_MAX_WAIT), thorough=llm)
        if embedder is None:
            # Load the search model now, so the first paper doesn't wait for it.
            threading.Thread(target=model.query, args=("warm up",), daemon=True).start()
        names = ", ".join(provider.label for provider in llm.providers)
        logging.getLogger("paperlens").info("Language models: %s", names or "none, add a key to .env")
        yield
        app.state.runner.stop()
        app.state.mailer.close()
        app.state.arxiv.close()
        store.close()

    # No public API documentation: only this app's own pages use the API.
    app = FastAPI(title="PaperLens", lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
    app.add_middleware(BodyLimit, max_mb=settings.max_upload_mb)
    # The one added last comes first.
    app.add_middleware(Gate)
    if settings.web_dir:
        app.add_middleware(Site, folder=settings.web_dir)
    app.add_middleware(ProxyHeadersMiddleware, trusted_hosts=PRIVATE_NETWORKS)
    app.include_router(accounts.router)
    app.include_router(analyses.router)
    app.include_router(chat.router)

    @app.exception_handler(ApiError)
    async def show_api_error(request: Request, error: ApiError):
        return JSONResponse(error.body(), status_code=error.status)

    @app.get("/config")
    def config(request: Request):
        """What the pages need to know before someone signs in. Never includes keys."""
        active = request.app.state.llm.providers
        return {
            "max_upload_mb": settings.max_upload_mb,
            "max_pages": settings.max_pages,
            "sign_ups": settings.allow_sign_ups,
            "mail": settings.mail_ready,
            "providers": [{"label": provider.label, "local": provider.local} for provider in active],
        }

    return app


app = create_app()
