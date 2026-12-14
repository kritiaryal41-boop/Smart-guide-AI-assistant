from fastapi.testclient import TestClient

from app import main
from app.database import Base


def test_user_upload_generation_revision_approval_and_isolation(tmp_path, monkeypatch):
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    from sqlalchemy.pool import StaticPool

    test_engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=test_engine)
    test_session = sessionmaker(bind=test_engine, autoflush=False, expire_on_commit=False)

    def override_db():
        db = test_session()
        try:
            yield db
        finally:
            db.close()

    main.app.dependency_overrides[main.get_db] = override_db
    monkeypatch.setattr(main.settings, "gemini_api_key", None)
    monkeypatch.setattr(main, "SessionLocal", test_session)
    monkeypatch.setattr(main, "workflow", main.build_workflow(str(tmp_path / "checkpoints.db")))
    client = TestClient(main.app)
    try:
        one = client.post(
            "/auth/register",
            json={"email": "one@example.com", "password": "secure-password-one"},
        )
        two = client.post(
            "/auth/register",
            json={"email": "two@example.com", "password": "secure-password-two"},
        )
        assert one.status_code == two.status_code == 201
        token = client.post(
            "/auth/login",
            data={"username": "one@example.com", "password": "secure-password-one"},
        )
        assert token.status_code == 200
        headers = {"Authorization": f"Bearer {token.json()['access_token']}"}

        upload = client.post(
            "/documents",
            headers=headers,
            files={
                "file": (
                    "notes.md",
                    "# LangGraph\nLangGraph stores state and routes a graph between nodes.\n"
                    "# CrewAI\nCrewAI coordinates role-based agents.\n",
                    "text/markdown",
                )
            },
        )
        assert upload.status_code == 201
        doc_id = upload.json()["id"]
        job_response = client.post(
            "/jobs",
            headers=headers,
            json={"document_id": doc_id, "topic": "LangGraph", "audience": "Beginner"},
        )
        assert job_response.status_code == 202
        job = client.get(f"/jobs/{job_response.json()['id']}", headers=headers).json()
        assert job["status"] == "reviewing"
        assert "Study Guide" in job["draft"]

        other_token = client.post(
            "/auth/login",
            data={"username": "two@example.com", "password": "secure-password-two"},
        ).json()["access_token"]
        other_headers = {"Authorization": f"Bearer {other_token}"}
        assert client.get(f"/jobs/{job['id']}", headers=other_headers).status_code == 404

        revised = client.post(
            f"/jobs/{job['id']}/review",
            headers=headers,
            json={"decision": "revise", "feedback": "Add a concise summary for new learners."},
        )
        assert revised.status_code == 200
        assert revised.json()["revision_count"] == 1
        assert len(client.get(f"/jobs/{job['id']}/revisions", headers=headers).json()) == 2
        assert client.get(f"/jobs/{job['id']}/download", headers=headers).status_code == 409
        revised_again = client.post(
            f"/jobs/{job['id']}/review",
            headers=headers,
            json={"decision": "revise", "feedback": "Clarify the main point."},
        )
        assert revised_again.status_code == 200
        assert revised_again.json()["revision_count"] == 2
        capped = client.post(
            f"/jobs/{job['id']}/review",
            headers=headers,
            json={"decision": "revise", "feedback": "One more change."},
        )
        assert capped.status_code == 409
        approved = client.post(
            f"/jobs/{job['id']}/review",
            headers=headers,
            json={"decision": "approve"},
        )
        assert approved.status_code == 200
        assert approved.json()["status"] == "approved"
        assert client.get(f"/jobs/{job['id']}/download", headers=headers).status_code == 200
    finally:
        main.app.dependency_overrides.clear()
        test_engine.dispose()
