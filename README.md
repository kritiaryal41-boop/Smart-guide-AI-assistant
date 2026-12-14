# Smart Study Guide & Technical Writer Assistant

A FastAPI backend that turns uploaded Markdown or text notes into topic-scoped study guides. Each user's documents and jobs are private to that account. The workflow records drafts and critiques, automatically checks basic structure and syntax, and pauses for human approval before enabling download.

## Requirements and setup

- Python 3.11, 3.12, or 3.13 (CrewAI does not currently support Python 3.14+)
- PowerShell commands below assume Windows.

```powershell
py -3.13 -m venv .venv313
.\.venv313\Scripts\Activate.ps1
python -m pip install -e ".[dev]"
Copy-Item .env.example .env
```

Use Python 3.13 for the CrewAI/Gemini integration. If you already created a virtual environment with Python 3.14 or newer, create `.venv313` as shown above; this leaves the existing environment untouched.

Set `JWT_SECRET` in `.env` to a long, random value before using the app beyond local development. Start the server:

```powershell
uvicorn app.main:app --reload
```

Open `http://127.0.0.1:8000/docs` to explore the API. SQLite is the default database; set `DATABASE_URL` to a SQLAlchemy PostgreSQL URL to use PostgreSQL.

Open `http://127.0.0.1:8000/` for the Studywise website. Register or sign in, upload `.md` or `.txt` notes, generate a guide, request revisions, approve it, and download the final Markdown.

## Optional CrewAI writing team

The app runs without a model key using a deterministic, source-quoted demo writer. To enable the four-agent LLM crew with the Gemini API, install the optional dependencies:

```powershell
pip install -e ".[ai]"
```

Create a Gemini API key in [Google AI Studio](https://aistudio.google.com/apikey), set `GEMINI_API_KEY` in `.env`, and restart the app. `GEMINI_MODEL` defaults to `gemini/gemini-3.6-flash`; change it if you want to use another model available to your API key. CrewAI's native Gemini integration uses the Google Gen AI SDK. CrewAI dependencies are optional because model access is not required for local development or tests. The crew consists of a Technical Outliner, Technical Writer, Code & Syntax Specialist, and Editorial & Style Reviewer, run sequentially on curated context.

## API walk-through

1. `POST /auth/register` with an email and password (minimum 10 characters).
2. `POST /auth/login` using form fields `username` (email) and `password`; use the returned bearer token.
3. `POST /documents` with a `.md` or `.txt` multipart file (maximum 1 MB).
4. `POST /jobs` with its `document_id`, `topic`, and `audience`.
5. Poll `GET /jobs/{job_id}`. A finished first draft has status `reviewing`; inspect `critique` and `GET /jobs/{job_id}/revisions`.
6. Submit `POST /jobs/{job_id}/review` with `{"decision":"revise","feedback":"..."}` to request a scoped revision, or `{"decision":"approve"}` to approve.
7. Download the approved Markdown from `GET /jobs/{job_id}/download`.

The workflow permits at most two revisions, including reviewer-requested revisions. An unapproved guide cannot be downloaded.

## Design choices

- **CrewAI handles content production:** the role-based team splits outlining, writing, syntax/code review, and editing. Each task receives the topic, audience, curated note excerpts, and (on a retry) only the current critique.
- **LangGraph handles workflow control:** typed state carries the topic, audience, curated context, outline, draft, critique, revision count, and approval status. A structural evaluator can route a draft through up to two retries. The human-review node uses a LangGraph interrupt; the SQLite checkpointer stores workflow checkpoints across API requests and process restarts.
- **FastAPI and SQLAlchemy handle the product boundary:** JWT authentication, ownership-scoped queries, upload validation, persistence, revision history, status, and approved downloads.

## Run tests

```powershell
pip install -e ".[dev]"
pytest
```

The API test exercises account isolation, upload, guide generation, a reviewer-requested revision, approval, and final download without requiring an LLM provider.
