import json
from unittest.mock import MagicMock, patch, call
from app.agents.outline_agent import run_outline_agent
from app.utils.json_validator import validate_outline_json
import pytest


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

RESEARCH = [{"subtopic": "AI History", "facts": ["AI coined in 1956"], "sources": ["https://example.com"]}]


# ---------- validate_outline_json unit tests ----------

def test_validate_valid_slides():
    is_valid, errors = validate_outline_json(VALID_SLIDES)
    assert is_valid
    assert errors == []


def test_validate_not_a_list():
    is_valid, errors = validate_outline_json({"slide_number": 1})
    assert not is_valid
    assert any("array" in e for e in errors)


def test_validate_missing_required_key():
    bad = [{"slide_number": 1, "slide_title": "T", "slide_type": "title_slide"}]  # missing bullet_points
    is_valid, errors = validate_outline_json(bad)
    assert not is_valid
    assert any("bullet_points" in e for e in errors)


def test_validate_invalid_slide_type():
    bad = [{**VALID_SLIDES[0], "slide_type": "unknown_type"}]
    is_valid, errors = validate_outline_json(bad)
    assert not is_valid
    assert any("slide_type" in e for e in errors)


def test_validate_optional_fields_allowed():
    slide = {**VALID_SLIDES[0], "chart_data": {"labels": []}, "image_query": "cats"}
    is_valid, errors = validate_outline_json([slide])
    assert is_valid


# ---------- run_outline_agent integration tests ----------

@patch("app.agents.outline_agent.log_agent_trace")
@patch("app.agents.outline_agent.save_outline")
@patch("app.agents.outline_agent.call_llm")
def test_outline_agent_valid_first_attempt(mock_call_llm, mock_save_outline, mock_log_trace):
    mock_call_llm.return_value = _llm_response(json.dumps(VALID_SLIDES))
    db = MagicMock()

    result = run_outline_agent(
        topic="AI", num_slides=2, style_preference="professional",
        research_results=RESEARCH, run_id="run-1", db=db,
    )

    assert result == VALID_SLIDES
    assert mock_call_llm.call_count == 1
    mock_save_outline.assert_called_once()
    mock_log_trace.assert_called_once()
    assert mock_log_trace.call_args.kwargs["agent_name"] == "outline_agent"


@patch("app.agents.outline_agent.log_agent_trace")
@patch("app.agents.outline_agent.save_outline")
@patch("app.agents.outline_agent.call_llm")
def test_outline_agent_retry_succeeds(mock_call_llm, mock_save_outline, mock_log_trace):
    invalid_slides = [{"slide_number": 1}]  # missing required keys
    mock_call_llm.side_effect = [
        _llm_response(json.dumps(invalid_slides)),
        _llm_response(json.dumps(VALID_SLIDES)),
    ]
    db = MagicMock()

    result = run_outline_agent(
        topic="AI", num_slides=2, style_preference="casual",
        research_results=RESEARCH, run_id="run-2", db=db,
    )

    assert result == VALID_SLIDES
    assert mock_call_llm.call_count == 2
    # retry message should mention the validation errors
    retry_msg = mock_call_llm.call_args_list[1][1]["messages"][0]["content"]
    assert "validation" in retry_msg.lower() or "errors" in retry_msg.lower()
    mock_save_outline.assert_called_once()


@patch("app.agents.outline_agent.log_agent_trace")
@patch("app.agents.outline_agent.save_outline")
@patch("app.agents.outline_agent.call_llm")
def test_outline_agent_raises_after_two_failures(mock_call_llm, mock_save_outline, mock_log_trace):
    invalid_slides = [{"slide_number": 1}]
    mock_call_llm.return_value = _llm_response(json.dumps(invalid_slides))
    db = MagicMock()

    with pytest.raises(RuntimeError, match="failed validation after retry"):
        run_outline_agent(
            topic="AI", num_slides=2, style_preference="minimal",
            research_results=RESEARCH, run_id="run-3", db=db,
        )

    assert mock_call_llm.call_count == 2
    mock_save_outline.assert_not_called()
