from fastapi.testclient import TestClient

from app.main import app


def test_website_and_static_assets_are_served():
    client = TestClient(app)

    page = client.get("/")
    assert page.status_code == 200
    assert "Studywise" in page.text
    assert "/static/app.js" in page.text

    script = client.get("/static/app.js")
    stylesheet = client.get("/static/styles.css")
    assert script.status_code == stylesheet.status_code == 200
    assert "Create my study guide" in page.text
    assert "reviewJob" in script.text
