"""
API tests. All external dependencies (DB, agents, pipeline) are mocked so
no real MySQL connection or API calls are needed.
"""
import os
os.environ.setdefault("DATABASE_URL", "mysql+pymysql://user:pass@localhost/test")
os.environ.setdefault("OPENROUTER_API_KEY", "test")
os.environ.setdefault("TAVILY_API_KEY", "test")

# Pre-import every app module so patch() can resolve dotted names via sys.modules
import app.main                        # noqa: E402
import app.api.routes_generate         # noqa: E402
import app.api.routes_runs             # noqa: E402
import app.api.routes_debug            # noqa: E402

from unittest.mock import MagicMock, patch
import pytest
from fastapi.testclient import TestClient


# ── Shared fake data ──────────────────────────────────────────────────────────

@pytest.fixture()
def fake_run():
    run = MagicMock()
    run.run_id = "test-run-001"
    run.topic = "Artificial Intelligence"
    run.num_slides = 5
    run.style_preference = "professional"
    run.status = "queued"
    run.created_at = "2024-01-01T00:00:00"
    run.completed_at = None
    run.output_file_path = None
    return run


@pytest.fixture()
def app_client(fake_run):
    db_mock = MagicMock()

    def fake_get_db():
        yield db_mock

    with patch("app.main.init_db"), \
         patch("app.api.routes_generate.get_db", fake_get_db), \
         patch("app.api.routes_runs.get_db", fake_get_db), \
         patch("app.api.routes_debug.get_db", fake_get_db), \
         patch("app.api.routes_generate.create_run", return_value=fake_run), \
         patch("app.api.routes_runs.list_runs", return_value=[fake_run]), \
         patch("app.api.routes_runs.get_run", return_value=None), \
         patch("app.api.routes_debug.get_research_by_run", return_value=[]), \
         patch("app.api.routes_debug.get_latest_outline", return_value=None), \
         patch("app.api.routes_debug.get_trace_by_run", return_value=[]), \
         patch("app.api.routes_generate.run_pipeline") as mock_pipeline:

        with TestClient(app.main.app, raise_server_exceptions=True) as c:
            yield c, mock_pipeline, fake_run


# ── Tests ─────────────────────────────────────────────────────────────────────

def test_post_generate_returns_run_id_and_queued_status(app_client):
    c, _, _ = app_client
    response = c.post("/generate", json={
        "topic": "Artificial Intelligence",
        "num_slides": 5,
        "style_preference": "professional",
    })
    assert response.status_code == 200
    data = response.json()
    assert data["run_id"] == "test-run-001"
    assert data["status"] == "queued"


def test_post_generate_schedules_pipeline_as_background_task(app_client):
    c, mock_pipeline, _ = app_client
    c.post("/generate", json={
        "topic": "Climate Change",
        "num_slides": 3,
        "style_preference": "minimal",
    })
    mock_pipeline.assert_called_once()
    kwargs = mock_pipeline.call_args.kwargs
    assert kwargs["topic"] == "Climate Change"
    assert kwargs["num_slides"] == 3
    assert kwargs["run_id"] == "test-run-001"


def test_get_runs_returns_list(app_client):
    c, _, fake_run = app_client
    response = c.get("/runs")
    assert response.status_code == 200
    data = response.json()
    assert isinstance(data, list)
    assert len(data) == 1
    assert data[0]["run_id"] == "test-run-001"
    assert data[0]["topic"] == "Artificial Intelligence"
    assert data[0]["status"] == "queued"


def test_get_run_status_returns_404_for_nonexistent_run(app_client):
    c, _, _ = app_client
    # routes_runs.get_run is patched to return None
    response = c.get("/runs/nonexistent-run-id/status")
    assert response.status_code == 404
    assert "not found" in response.json()["detail"].lower()


def test_get_run_download_returns_400_when_not_completed(app_client, fake_run):
    c, _, _ = app_client
    fake_run.status = "researching"
    with patch("app.api.routes_runs.get_run", return_value=fake_run):
        response = c.get("/runs/test-run-001/download")
    assert response.status_code == 400
    assert "not completed" in response.json()["detail"].lower()


def test_delete_run_returns_404_for_nonexistent_run(app_client):
    c, _, _ = app_client
    response = c.delete("/runs/does-not-exist")
    assert response.status_code == 404
