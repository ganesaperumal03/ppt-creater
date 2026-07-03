import json
from unittest.mock import MagicMock, patch
from app.agents.reviewer_agent import run_reviewer_agent


def _llm_response(content: str) -> dict:
    return {"choices": [{"message": {"content": content}}]}


VALID_SLIDES = [
    {
        "slide_number": 1,
        "slide_title": "Introduction",
        "slide_type": "title_slide",
        "bullet_points": ["Overview of AI"],
    },
    {
        "slide_number": 2,
        "slide_title": "Applications",
        "slide_type": "bullet_content",
        "bullet_points": ["Healthcare", "Finance"],
    },
]

REVISED_SLIDES = [
    {
        "slide_number": 1,
        "slide_title": "Introduction to AI",
        "slide_type": "title_slide",
        "bullet_points": ["A comprehensive overview"],
    },
    {
        "slide_number": 2,
        "slide_title": "Real-world Applications",
        "slide_type": "bullet_content",
        "bullet_points": ["Healthcare diagnostics", "Financial modelling"],
    },
]


@patch("app.agents.reviewer_agent.log_agent_trace")
@patch("app.agents.reviewer_agent.save_outline")
@patch("app.agents.reviewer_agent.call_llm")
def test_reviewer_approves_on_first_check(mock_call_llm, mock_save_outline, mock_log_trace):
    mock_call_llm.return_value = _llm_response(
        json.dumps({"approved": True, "suggested_changes": []})
    )
    db = MagicMock()

    result = run_reviewer_agent(slide_json=VALID_SLIDES, run_id="run-1", db=db)

    assert result == VALID_SLIDES
    assert mock_call_llm.call_count == 1
    mock_save_outline.assert_not_called()
    mock_log_trace.assert_called_once()
    trace_kwargs = mock_log_trace.call_args.kwargs
    assert trace_kwargs["agent_name"] == "reviewer_agent"
    assert "approved=True" in trace_kwargs["output_summary"]


@patch("app.agents.reviewer_agent.log_agent_trace")
@patch("app.agents.reviewer_agent.save_outline")
@patch("app.agents.reviewer_agent.call_llm")
def test_reviewer_rejects_then_revision_succeeds(mock_call_llm, mock_save_outline, mock_log_trace):
    mock_call_llm.side_effect = [
        # First call: reviewer rejects
        _llm_response(json.dumps({
            "approved": False,
            "suggested_changes": ["Add more detail to bullet points", "Improve slide titles"],
        })),
        # Second call: revised outline
        _llm_response(json.dumps(REVISED_SLIDES)),
    ]
    db = MagicMock()

    result = run_reviewer_agent(slide_json=VALID_SLIDES, run_id="run-2", db=db)

    assert result == REVISED_SLIDES
    assert mock_call_llm.call_count == 2
    mock_save_outline.assert_called_once()
    saved_arg = mock_save_outline.call_args.kwargs
    assert saved_arg["run_id"] == "run-2"
    assert saved_arg["slide_json"] == REVISED_SLIDES
    mock_log_trace.assert_called_once()
    assert "approved=False" in mock_log_trace.call_args.kwargs["output_summary"]


@patch("app.agents.reviewer_agent.log_agent_trace")
@patch("app.agents.reviewer_agent.save_outline")
@patch("app.agents.reviewer_agent.call_llm")
def test_reviewer_call_fails_returns_original(mock_call_llm, mock_save_outline, mock_log_trace):
    mock_call_llm.side_effect = RuntimeError("OpenRouter is down")
    db = MagicMock()

    result = run_reviewer_agent(slide_json=VALID_SLIDES, run_id="run-3", db=db)

    assert result == VALID_SLIDES
    mock_save_outline.assert_not_called()
    mock_log_trace.assert_called_once()


@patch("app.agents.reviewer_agent.log_agent_trace")
@patch("app.agents.reviewer_agent.save_outline")
@patch("app.agents.reviewer_agent.call_llm")
def test_reviewer_malformed_response_treated_as_approved(mock_call_llm, mock_save_outline, mock_log_trace):
    mock_call_llm.return_value = _llm_response("not valid json at all")
    db = MagicMock()

    result = run_reviewer_agent(slide_json=VALID_SLIDES, run_id="run-4", db=db)

    # Malformed response => treated as approved, original returned unchanged
    assert result == VALID_SLIDES
    mock_save_outline.assert_not_called()
    assert mock_call_llm.call_count == 1
