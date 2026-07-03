import json
from unittest.mock import MagicMock, patch
from app.agents.research_agent import run_research_agent


def _llm_response(content: str) -> dict:
    return {"choices": [{"message": {"content": content}}]}


FAKE_SUBTOPICS = ["History of AI", "AI in Healthcare"]

FAKE_SEARCH_RESULTS = [
    {"title": "AI Overview", "url": "https://example.com/ai", "content": "AI has a rich history."},
]

FAKE_COMBINED_RESEARCH = [
    {
        "subtopic": "History of AI",
        "facts": ["AI was coined in 1956.", "Deep learning emerged in the 2010s."],
        "sources": ["https://example.com/ai"],
    },
    {
        "subtopic": "AI in Healthcare",
        "facts": ["AI aids diagnosis."],
        "sources": ["https://example.com/health"],
    },
]


@patch("app.agents.research_agent.log_agent_trace")
@patch("app.agents.research_agent.save_research")
@patch("app.agents.research_agent.call_search")
@patch("app.agents.research_agent.call_llm")
def test_run_research_agent(mock_call_llm, mock_call_search, mock_save_research, mock_log_trace):
    # First call: subtopics; second call: combined research for all subtopics
    mock_call_llm.side_effect = [
        _llm_response(json.dumps(FAKE_SUBTOPICS)),
        _llm_response(json.dumps(FAKE_COMBINED_RESEARCH)),
    ]
    mock_call_search.return_value = FAKE_SEARCH_RESULTS

    db = MagicMock()
    results = run_research_agent(topic="Artificial Intelligence", run_id="run-123", db=db)

    assert len(results) == 2
    assert results[0]["subtopic"] == "History of AI"
    assert isinstance(results[0]["facts"], list)
    assert isinstance(results[0]["sources"], list)
    assert results[1]["subtopic"] == "AI in Healthcare"

    # call_search called once per subtopic; call_llm called exactly twice (subtopics + combined)
    assert mock_call_search.call_count == 2
    assert mock_call_llm.call_count == 2
    assert mock_save_research.call_count == 2
    mock_log_trace.assert_called_once()
    call_kwargs = mock_log_trace.call_args.kwargs
    assert call_kwargs["agent_name"] == "research_agent"
    assert call_kwargs["step_index"] == 1


@patch("app.agents.research_agent.log_agent_trace")
@patch("app.agents.research_agent.save_research")
@patch("app.agents.research_agent.call_search")
@patch("app.agents.research_agent.call_llm")
def test_research_agent_skips_failed_search(mock_call_llm, mock_call_search, mock_save_research, mock_log_trace):
    """If search fails for one subtopic, that subtopic is excluded from the LLM call."""
    mock_call_llm.side_effect = [
        _llm_response(json.dumps(["Good Topic", "Bad Topic"])),
        _llm_response(json.dumps([
            {
                "subtopic": "Good Topic",
                "facts": ["A fact."],
                "sources": ["https://example.com"],
            }
        ])),
    ]
    mock_call_search.side_effect = [
        FAKE_SEARCH_RESULTS,  # Good Topic succeeds
        Exception("Search API error"),  # Bad Topic fails
    ]

    db = MagicMock()
    results = run_research_agent(topic="Mixed Quality", run_id="run-456", db=db)

    assert len(results) == 1
    assert results[0]["subtopic"] == "Good Topic"
    assert mock_save_research.call_count == 1


@patch("app.agents.research_agent.log_agent_trace")
@patch("app.agents.research_agent.save_research")
@patch("app.agents.research_agent.call_search")
@patch("app.agents.research_agent.call_llm")
def test_research_agent_handles_invalid_llm_json(mock_call_llm, mock_call_search, mock_save_research, mock_log_trace):
    """If the combined LLM response is invalid JSON, the agent returns an empty list."""
    mock_call_llm.side_effect = [
        _llm_response(json.dumps(["Topic A"])),
        _llm_response("not valid json"),
    ]
    mock_call_search.return_value = FAKE_SEARCH_RESULTS

    db = MagicMock()
    results = run_research_agent(topic="Bad JSON", run_id="run-789", db=db)

    assert results == []
    mock_save_research.assert_not_called()
