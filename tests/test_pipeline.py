from unittest.mock import MagicMock, patch, call
from app.orchestration.pipeline import run_pipeline
from app.orchestration.run_state import RESEARCHING, OUTLINING, REVIEWING, BUILDING, COMPLETED, FAILED

FAKE_RESEARCH = [{"subtopic": "AI History", "facts": ["fact1"], "sources": ["https://example.com"]}]
FAKE_SLIDES = [
    {"slide_number": 1, "slide_title": "Intro", "slide_type": "title_slide", "bullet_points": ["Hi"]},
]
FAKE_FILE_PATH = "/app/storage/output/run-1.pptx"


def _make_patches(research_return=None, outline_return=None, reviewer_return=None, build_return=None,
                  research_raises=None, outline_raises=None, reviewer_raises=None, build_raises=None):
    """Return a dict of patch targets and their configured mocks."""
    mocks = {}

    def _apply(name, target, return_value, raises):
        m = MagicMock()
        if raises:
            m.side_effect = raises
        elif return_value is not None:
            m.return_value = return_value
        mocks[name] = (target, m)

    _apply("research", "app.orchestration.pipeline.run_research_agent", FAKE_RESEARCH, research_raises)
    _apply("outline", "app.orchestration.pipeline.run_outline_agent", FAKE_SLIDES, outline_raises)
    _apply("reviewer", "app.orchestration.pipeline.run_reviewer_agent",
           reviewer_return or FAKE_SLIDES, reviewer_raises)
    _apply("build", "app.orchestration.pipeline.build_ppt", FAKE_FILE_PATH, build_raises)
    return mocks


def _run_with_patches(mocks, **kwargs):
    targets = {name: target for name, (target, _) in mocks.items()}
    mock_objs = {name: m for name, (_, m) in mocks.items()}

    with patch(mocks["research"][0], mock_objs["research"]), \
         patch(mocks["outline"][0], mock_objs["outline"]), \
         patch(mocks["reviewer"][0], mock_objs["reviewer"]), \
         patch(mocks["build"][0], mock_objs["build"]), \
         patch("app.orchestration.pipeline.transition_status") as mock_transition, \
         patch("app.orchestration.pipeline.set_output_path") as mock_set_path:
        result = run_pipeline(**kwargs)
        return result, mock_objs, mock_transition, mock_set_path


BASE_KWARGS = dict(run_id="run-1", topic="AI", num_slides=5, style_preference="professional", db=MagicMock())


def test_happy_path_all_stages_succeed():
    mocks = _make_patches()
    result, agents, mock_transition, mock_set_path = _run_with_patches(mocks, **BASE_KWARGS)

    assert result["status"] == COMPLETED
    assert result["output_file_path"] == FAKE_FILE_PATH
    assert result["run_id"] == "run-1"

    agents["research"].assert_called_once_with(topic="AI", run_id="run-1", db=BASE_KWARGS["db"])
    agents["outline"].assert_called_once()
    agents["reviewer"].assert_called_once()
    agents["build"].assert_called_once()
    mock_set_path.assert_called_once_with(db=BASE_KWARGS["db"], run_id="run-1", file_path=FAKE_FILE_PATH)

    # Verify status transitions in order
    transition_calls = [c.args[2] for c in mock_transition.call_args_list]
    assert transition_calls == [RESEARCHING, OUTLINING, REVIEWING, BUILDING, COMPLETED]


def test_research_failure_sets_failed_skips_remaining():
    mocks = _make_patches(research_raises=RuntimeError("Tavily down"))
    result, agents, mock_transition, mock_set_path = _run_with_patches(mocks, **BASE_KWARGS)

    assert result["status"] == FAILED
    assert result["output_file_path"] is None

    agents["outline"].assert_not_called()
    agents["reviewer"].assert_not_called()
    agents["build"].assert_not_called()
    mock_set_path.assert_not_called()

    transition_calls = [c.args[2] for c in mock_transition.call_args_list]
    assert RESEARCHING in transition_calls
    assert FAILED in transition_calls
    assert OUTLINING not in transition_calls


def test_build_failure_sets_failed_after_successful_earlier_stages():
    mocks = _make_patches(build_raises=RuntimeError("Disk full"))
    result, agents, mock_transition, mock_set_path = _run_with_patches(mocks, **BASE_KWARGS)

    assert result["status"] == FAILED
    assert result["output_file_path"] is None

    # All earlier stages ran
    agents["research"].assert_called_once()
    agents["outline"].assert_called_once()
    agents["reviewer"].assert_called_once()
    agents["build"].assert_called_once()

    # Output path was never persisted
    mock_set_path.assert_not_called()

    transition_calls = [c.args[2] for c in mock_transition.call_args_list]
    assert BUILDING in transition_calls
    assert FAILED in transition_calls
    assert COMPLETED not in transition_calls
