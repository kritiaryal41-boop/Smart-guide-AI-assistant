import logging
from pathlib import Path

from fastapi import BackgroundTasks, Depends, FastAPI, File, Form, HTTPException, UploadFile, status
from fastapi.responses import FileResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import settings
from app.database import Base, SessionLocal, engine, get_db
from app.models import Document, Revision, StudyJob, User
from app.schemas import DocumentRead, JobCreate, JobRead, ReviewRequest, RevisionRead, Token, UserCreate
from app.security import create_access_token, get_current_user, hash_password, verify_password
from app.workflow import build_workflow, resume_workflow, start_workflow

Base.metadata.create_all(bind=engine)
app = FastAPI(title="Smart Study Guide Assistant", version="0.1.0")
logger = logging.getLogger(__name__)
workflow = build_workflow(settings.langgraph_checkpoint_db)
STATIC_DIR = Path(__file__).parent / "static"
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")
MAX_UPLOAD_BYTES = 1_000_000
ALLOWED_SUFFIXES = {".md", ".txt"}


@app.get("/", include_in_schema=False)
def home():
    return FileResponse(STATIC_DIR / "index.html")


@app.post("/auth/register", status_code=status.HTTP_201_CREATED)
def register(payload: UserCreate, db: Session = Depends(get_db)):
    email = str(payload.email).lower()
    if db.scalar(select(User).where(User.email == email)):
        raise HTTPException(status_code=409, detail="An account with this email already exists")
    user = User(email=email, password_hash=hash_password(payload.password))
    db.add(user)
    db.commit()
    return {"id": user.id, "email": user.email}


@app.post("/auth/login", response_model=Token)
def login(username: str = Form(...), password: str = Form(...), db: Session = Depends(get_db)):
    user = db.scalar(select(User).where(User.email == username.lower()))
    if user is None or not verify_password(password, user.password_hash):
        raise HTTPException(status_code=401, detail="Incorrect email or password")
    return Token(access_token=create_access_token(user.id))


@app.post("/documents", response_model=DocumentRead, status_code=status.HTTP_201_CREATED)
async def upload_document(
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    suffix = Path(file.filename or "").suffix.lower()
    if suffix not in ALLOWED_SUFFIXES:
        raise HTTPException(status_code=415, detail="Only .md and .txt files are supported")
    data = await file.read(MAX_UPLOAD_BYTES + 1)
    if len(data) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail="File exceeds the 1 MB upload limit")
    try:
        content = data.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise HTTPException(status_code=400, detail="Upload must be a UTF-8 text file") from exc
    if not content.strip():
        raise HTTPException(status_code=400, detail="Upload cannot be empty")
    document = Document(
        owner_id=current_user.id,
        filename=Path(file.filename or "notes.txt").name,
        content=content,
    )
    db.add(document)
    db.commit()
    db.refresh(document)
    return document


@app.get("/documents", response_model=list[DocumentRead])
def list_documents(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return list(
        db.scalars(select(Document).where(Document.owner_id == current_user.id).order_by(Document.created_at.desc()))
    )


def _owned_job(db: Session, job_id: str, owner_id: str) -> StudyJob:
    job = db.scalar(select(StudyJob).where(StudyJob.id == job_id, StudyJob.owner_id == owner_id))
    if job is None:
        raise HTTPException(status_code=404, detail="Study guide job not found")
    return job


def _save_revision(db: Session, job: StudyJob) -> None:
    db.add(
        Revision(
            job_id=job.id,
            revision_number=job.revision_count,
            draft=job.draft or "",
            critique=job.critique,
        )
    )
    db.commit()


def _generate(job_id: str) -> None:
    with SessionLocal() as db:
        job = db.get(StudyJob, job_id)
        if job is None:
            return
        document = db.get(Document, job.document_id)
        if document is None:
            job.status, job.error = "failed", "Source document was deleted"
            db.commit()
            return
        job.status = "drafting"
        db.commit()
        try:
            result, _ = start_workflow(workflow, job.id, document.content, job.topic, job.audience)
            job.draft = result.get("draft")
            job.critique = result.get("critique") or None
            job.revision_count = result.get("revision_count", 0)
            job.status = "reviewing"
            _save_revision(db, job)
        except Exception as exc:
            logger.exception("Study guide generation failed for job %s", job.id)
            job.status = "failed"
            job.error = str(exc)[:1000]
            db.commit()


@app.post("/jobs", response_model=JobRead, status_code=status.HTTP_202_ACCEPTED)
def create_job(
    payload: JobCreate,
    background_tasks: BackgroundTasks,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    document = db.scalar(
        select(Document).where(Document.id == payload.document_id, Document.owner_id == current_user.id)
    )
    if document is None:
        raise HTTPException(status_code=404, detail="Source document not found")
    job = StudyJob(
        owner_id=current_user.id,
        document_id=document.id,
        topic=payload.topic.strip(),
        audience=payload.audience.strip(),
    )
    db.add(job)
    db.commit()
    db.refresh(job)
    background_tasks.add_task(_generate, job.id)
    return job


@app.get("/jobs", response_model=list[JobRead])
def list_jobs(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return list(
        db.scalars(select(StudyJob).where(StudyJob.owner_id == current_user.id).order_by(StudyJob.created_at.desc()))
    )


@app.get("/jobs/{job_id}", response_model=JobRead)
def get_job(job_id: str, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return _owned_job(db, job_id, current_user.id)


@app.get("/jobs/{job_id}/revisions", response_model=list[RevisionRead])
def list_revisions(job_id: str, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    _owned_job(db, job_id, current_user.id)
    return list(
        db.scalars(select(Revision).where(Revision.job_id == job_id).order_by(Revision.revision_number))
    )


@app.post("/jobs/{job_id}/review", response_model=JobRead)
def review_job(
    job_id: str,
    payload: ReviewRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    job = _owned_job(db, job_id, current_user.id)
    if job.status != "reviewing":
        raise HTTPException(status_code=409, detail="Job is not waiting for review")
    if payload.decision == "revise" and not (payload.feedback or "").strip():
        raise HTTPException(status_code=422, detail="Feedback is required when requesting a revision")
    if payload.decision == "revise" and job.revision_count >= 2:
        raise HTTPException(status_code=409, detail="The maximum of two revisions has been reached")
    try:
        config = {"configurable": {"thread_id": job.id}}
        result = resume_workflow(workflow, config, payload.decision, payload.feedback)
    except Exception as exc:
        logger.exception("Study guide review failed for job %s", job.id)
        job.status = "failed"
        job.error = str(exc)[:1000]
        db.commit()
        raise HTTPException(status_code=500, detail="Could not resume the study guide workflow") from exc
    job.draft = result.get("draft", job.draft)
    job.critique = result.get("critique") or None
    job.revision_count = result.get("revision_count", job.revision_count)
    job.status = result.get("approval_status", "reviewing")
    _save_revision(db, job)
    db.refresh(job)
    return job


@app.get("/jobs/{job_id}/download", response_class=PlainTextResponse)
def download_job(
    job_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    job = _owned_job(db, job_id, current_user.id)
    if job.status != "approved" or not job.draft:
        raise HTTPException(status_code=409, detail="Only approved study guides can be downloaded")
    return PlainTextResponse(
        job.draft,
        media_type="text/markdown",
        headers={"Content-Disposition": f'attachment; filename="study-guide-{job.id}.md"'},
    )
