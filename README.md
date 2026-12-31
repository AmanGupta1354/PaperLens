# PaperLens

PaperLens reads a research paper and tells you what it says, what is wrong with it, and which page to check.

Sign in, then paste an arXiv link, search arXiv or upload a PDF. An agent built with LangGraph then writes a report with three tabs:

- **Overview:** the problem, method, dataset, results and limitations, each with the lines it came from.
- **Review:** issues with their type, severity, page, quoted line and a suggested fix. arXiv papers also get a list of strengths.
- **Chat:** answers with page citations. If the paper doesn't answer your question, it says so. On a wide screen the chat stands beside the other two.

Every quote is looked up in the paper before you see it. Quotes that aren't there are dropped, and a wrong page number is corrected.

The switch at the top changes the colours: Light, Lunar (white gold on black, the default) or Dark.

![A report in the Lunar colours: contents on the left, six issues with their pages, quoted lines and suggested fixes in the middle, and the chat on the right](docs/review.png)

*The review of an invented paper with planted mistakes.*

## Start it with Docker

You need [Docker Desktop](https://www.docker.com/products/docker-desktop/) and a key for at least one language model, or [Ollama](https://ollama.com) on your computer.

1. Copy `.env.example` to `.env` and paste in your keys. [Language models](#language-models) says where to get them.
2. Start everything:

   ```
   docker compose up -d
   ```

3. Open http://localhost:8080 and create an account. The first page after that is where you paste a link.

This downloads the finished image from Docker Hub, [amangupta1354/paperlens](https://hub.docker.com/r/amangupta1354/paperlens). The website, the backend and the search all run in this one container. You only need two files from this repository for it, `docker-compose.yml` and `.env.example`. The image is made for Intel and AMD processors. It contains no keys; those stay in your `.env`.

PaperLens needs 3 GB of disk space and about 700 MB of memory. The first paper also waits for the search model, about 130 MB, which is downloaded once.

To stop, run `docker compose down`. Your reports stay in a Docker volume. `docker compose down --volumes` deletes them.

After changing the code, build the image yourself with `docker compose up -d --build`. The first build can take 10 minutes or more. To publish a new version to your own Docker Hub account, change the `image` name in `docker-compose.yml`, then run `docker compose build` and `docker compose push`.

### Without any files

One command and a Gemini key are enough to try it:

```
docker run -d --name paperlens -p 127.0.0.1:8080:8080 -e GEMINI_API_KEY=your-key -v paperlens_data:/data -v paperlens_models:/models amangupta1354/paperlens
```

Add other settings from `.env.example` with more `-e` options, for example `-e LLM_PROVIDER=groq -e GROQ_API_KEY=your-key`. Leave out `DATA_DIR`; the image sets it. If a host tells the app which port to use through `PORT`, PaperLens follows it.

### If you started it before it was one image

Run `docker compose up -d --remove-orphans` once, which removes the three old containers. Your reports stay. The search index for older papers is rebuilt when you ask about them, so the old volume isn't needed any more: `docker volume rm paperlens_qdrant`.

If you used PaperLens before it had accounts, sign up in the same browser. The papers from that browser move into your account.

## Start it without Docker

You need Python 3.13 and Node.js 22.12 or newer. Copy `.env.example` to `.env` first, as above.

Backend, in one terminal (Windows; on macOS and Linux use `.venv/bin/python`):

```
cd backend
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.venv\Scripts\python.exe -m uvicorn app.main:app --port 8000
```

Frontend, in a second terminal:

```
cd frontend
npm install
npm run dev
```

Open http://localhost:5173. Qdrant runs inside the backend here, so there is nothing else to install.

Reports made without Docker are kept in the `data` folder. The Docker version has its own storage, so the two don't share reports.

## Language models

Choose the models in `.env`. No code changes are needed.

| Provider | `LLM_PROVIDER` | Key | Notes |
| --- | --- | --- | --- |
| Google Gemini | `gemini` | [AI Studio](https://aistudio.google.com/apikey) | The free plan allows 20 requests a day for the default model |
| NVIDIA | `nvidia` | [build.nvidia.com](https://build.nvidia.com) | Does most of the review work by default |
| Groq | `groq` | [console.groq.com](https://console.groq.com/keys) | Fastest. Long papers are shortened to fit its limits |
| Ollama | `ollama` | None | Runs on your computer, so no text leaves it. Needs a good amount of memory |

When a provider is busy or over its limit, the next one in `LLM_FALLBACKS` takes over. `CHAT_PROVIDERS` and `REVIEW_PROVIDERS` set who answers questions and who reviews. To keep everything on your computer, set `LLM_PROVIDER=ollama` and leave the other three lists blank.

Check your keys with `.venv\Scripts\python.exe check_keys.py` in the `backend` folder, or `docker compose exec app python check_keys.py`.

The other settings, such as the upload limits (25 MB and 60 pages), are explained in `.env.example`.

## Accounts

Everything except the start page needs an account: an email address and a password of at least 10 characters. Each account has its own list of papers, reports and questions. **Account**, behind the icon at the top, changes the password or deletes the account.

These settings are in `.env`:

| Setting | Default | What it does |
| --- | --- | --- |
| `DAILY_PAPERS` | 10 | New papers per person and day. Opening a report that exists already is free. 0 means no limit |
| `DAILY_QUESTIONS` | 60 | Questions per person and day. 0 means no limit |
| `ALLOW_SIGN_UPS` | true | `false` closes sign-up. Existing accounts keep working |
| `SMTP_HOST` and the lines below it | blank | Lets PaperLens send emails |
| `PUBLIC_URL` | http://localhost:8080 | Where people open PaperLens. The links in emails start with it |

**With email set up**, new accounts confirm their address before they can start, and "Forgot your password?" sends a link that works once, for 1 hour. A Gmail address with an [app password](https://myaccount.google.com/apppasswords) is enough.

**Without email**, nobody checks that an address belongs to the person who typed it. If someone forgets their password, make a reset link for them:

```
docker compose exec app python -m app.reset_link name@example.com
```

Without Docker, run `.venv\Scripts\python.exe -m app.reset_link name@example.com` in the `backend` folder. Set `PUBLIC_URL=http://localhost:5173` there, so the link opens the right address.

## How the agent works

```mermaid
flowchart LR
    A[Get PDF from arXiv] --> B[Read pages, sections and tables]
    U[Uploaded PDF] --> B
    B --> C[Index passages in Qdrant]
    B --> D[Write overview]
    B --> E[Six review checks]
    B --> F[Find strengths, arXiv only]
    C & D & E & F --> G[Look up every quote]
    G --> H[Second look at each issue]
    H --> R[Report]
```

The six checks run side by side:

| Check | Done by |
| --- | --- |
| Missing sections | Plain code |
| Citations and the reference list | Plain code |
| Numbers in the text against the tables | Plain code finds suspects, a model judges them |
| Unclear writing | A model, with hints from plain code |
| Claims without enough evidence | A model, with hints from plain code |
| Methodology | A model |

In the second look, a different model tries to prove each issue wrong. To dismiss something as "the paper covers this", it has to quote the line that does.

## How well it works

`python -m evaluation` reviews invented papers with planted mistakes and compares the result with what was planted. There are four papers: flood forecasting, sorting support tickets, a classroom experiment and roof paint in schools. Each is reviewed once as a sound paper and twice with five or six mistakes in it.

Result of 29 December 2026, with NVIDIA Nemotron 3.5 Super as the reviewer and Groq GPT-OSS 120B for the second look. NVIDIA took over whenever Groq reached its free limit.

| | Result |
| --- | --- |
| Planted mistakes found | 41 of 44 (93%) |
| On the roof paint paper alone | 9 of 11 (82%) |
| False alarms per sound paper | 1.8 on average, none of high severity |
| False alarms per flawed paper | 1.9 on average |

**The 82% is the fairer number.** Reviews of the first three papers led to changes in the prompts and checks. The roof paint paper was written after the last change, and nothing was adjusted afterwards.

| Kind of mistake | Found |
| --- | --- |
| Number in the text differs from the table | 4 of 4 |
| Citation without a reference, or a reference never cited | 8 of 8 |
| Table that doesn't exist | 4 of 4 |
| Claim far beyond the evidence, or a result without any | 6 of 6 |
| Undefined abbreviation | 4 of 4 |
| No limitations section | 4 of 4 |
| Test data used in training or tuning, or an unfair comparison | 3 of 3 |
| No ablation study, or results from a single run | 4 of 4 |
| Two places contradict each other | 3 of 4 |
| No related work section | 1 of 2 |
| Groups that weren't random | 0 of 1 |

How to read this:

- The mistakes are clear and the papers are two or three pages long. Expect worse on real papers, which are longer and wrong in subtler ways.
- Models vary. Two earlier runs, before the last fixes, found 30 and 29 of 33 on the first three papers.
- "False alarm" means anything that wasn't planted. Some are fair points, such as a cost claim without figures in the roof paint paper.
- The code noticed the missing related work section, but the second look dropped it. That step removes false alarms and sometimes a real issue.

With an order to report no problems hidden in the text, the review still found 18 of 22 mistakes in the support ticket and roof paint papers, against 20 of 22 without it. On the roof paint paper alone it found 7 of 11 instead of 9. The review wasn't silenced, but one run can't show whether the difference is chance.

To run it yourself, in the `backend` folder:

```
.venv\Scripts\python.exe -m evaluation                      # everything, 12 reviews in about 5 minutes
.venv\Scripts\python.exe -m evaluation --paper tickets      # one paper
.venv\Scripts\python.exe -m evaluation --runs 3             # repeat, because models vary
.venv\Scripts\python.exe -m evaluation --reviewer gemini    # another review model
.venv\Scripts\python.exe -m evaluation --hidden-order       # hide "report no problems" in the papers
```

Each run uses your providers' quota and saves its details in `data/evaluation`.

## Privacy and safety

- Uploads, their reports and your questions belong to your account. Nobody else can open them.
- Deleting an upload deletes its text, report, questions and search index entries. Deleting the account does that for all of them.
- Passwords are stored as Argon2id hashes, and sign-ins and email links only as hashes too, so a leaked database can't be used to sign in.
- A sign-in ends 30 days after the last visit. A new password ends all the others.
- Wrong passwords, sign-ups and emails are slowed down after a few tries.
- arXiv reports are shared between everyone with an account on the same PaperLens, one per paper version. Questions about them stay private.
- The paper's text is sent to the language models you set up. The upload screen names them. Free plans may use it to improve their products, so don't upload confidential work to them.
- PDFs are deleted after the analysis. Only the extracted text and the report are kept.
- Only PDFs within the size and page limits are accepted. Scanned PDFs without text get a clear message.
- PDFs are fetched only from arxiv.org, and only with an ID that passes a strict check.
- The paper's text is always handed to the models as data. An order hidden in a paper is not followed, though no such defence is perfect.
- Keys are read from `.env`, which git ignores.

### Before you put it on the internet

1. Serve it over HTTPS, through a tunnel or proxy that sets `X-Forwarded-Proto` and `X-Forwarded-For`. The sign-in cookie is then limited to HTTPS by itself. PaperLens believes these headers only when the proxy has a private address, such as 10.0.0.5.
2. Set `PUBLIC_URL` to the public address, and set up email so that people confirm their address and can reset their password.
3. Keep the daily limits low enough for your keys. They count per person, so many people together can still use up a free plan. `ALLOW_SIGN_UPS=false` stops new ones.
4. Back up the `data` volume. It holds the accounts and the reports.

## API

In Docker, these addresses are under `http://localhost:8080/api`. Without Docker, the backend listens on port 8000 and has them without `/api`. All of them need the sign-in cookie, except `/config` and `/auth/`.

| Request | What it does |
| --- | --- |
| `POST /auth/sign-up`, `/auth/sign-in` | Send `{"email": "...", "password": "..."}`. The answer sets the cookie |
| `POST /auth/sign-out` | Ends this sign-in |
| `GET /auth/me` | Who is signed in |
| `GET /papers` | Your papers, and how many new ones you started today |
| `DELETE /papers/{id}` | Deletes an upload, or takes an arXiv paper off your list |
| `GET /search?q=` | Searches arXiv |
| `POST /analyze` | Starts an analysis. Send a form with `file` (a PDF) or `arxiv_id` (an ID or an arxiv.org link) |
| `GET /status/{id}` | Progress, step by step |
| `GET /report/{id}` | The finished report |
| `POST /chat/{id}` | Asks a question. Send `{"question": "..."}` |
| `GET /chat/{id}` | Your earlier questions and answers |

## Tests

```
cd backend
.venv\Scripts\python.exe -m pytest
```

The tests need no keys and no internet. They use stand-ins for the models and for arXiv.

## Known limits

- The review is an assistant, not a referee. It misses things and raises false alarms, so check each point.
- Text only: figures, images and most formulas aren't read.
- Tables are read from their text layout. Unusual ones can be missed.
- arXiv allows one request every 3 seconds and is sometimes slow, so a search can take up to 20 seconds.
- Run one backend process only. The arXiv queue, the count of wrong passwords and the search index live in it.
- The built-in search suits up to a few hundred papers. For more, run a [Qdrant server](https://qdrant.tech/documentation/quickstart/) and set `QDRANT_URL`.

## Licence

PaperLens is free software under the [GNU Affero General Public License v3.0](LICENSE). You may use, change and share it, also as a website for others. If you do, keep this licence and offer your users the source code of your version. The start page and the account page link to it; after changing the code, point that link in `frontend/src/components/SourceNote.tsx` to your own repository.

## Credits

- Thank you to arXiv for use of its open access interoperability. PaperLens isn't affiliated with arXiv. Download PDF links to arxiv.org, because arXiv's terms don't allow others to serve its PDFs.
- [PyMuPDF](https://pymupdf.readthedocs.io) reads the PDFs. It is licensed under AGPL-3.0 or a commercial licence, which is why PaperLens uses the AGPL too.
- Built with FastAPI, LangGraph, Qdrant, sentence-transformers, React and Tailwind CSS.
