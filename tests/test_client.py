import pytest
from unittest.mock import patch, MagicMock


def _make_response(status_code: int, json_data: dict) -> MagicMock:
    r = MagicMock()
    r.status_code = status_code
    r.json.return_value = json_data
    r.text = str(json_data)
    return r


GOOD_RESPONSE = {"choices": [{"message": {"content": "hello"}}]}
RESOURCE_EXHAUSTED = {"error": {"message": "Resource exhausted", "code": 429}}
BAD_GATEWAY = {"error": {"message": "Bad gateway"}}


@patch("app.claude_client.client.requests.post")
def test_call_llm_succeeds_on_first_model(mock_post):
    mock_post.return_value = _make_response(200, GOOD_RESPONSE)

    from app.claude_client.client import call_llm
    result = call_llm(system_prompt="sys", messages=[{"role": "user", "content": "hi"}])

    assert result == GOOD_RESPONSE
    assert mock_post.call_count == 1


@patch("time.sleep", return_value=None)
@patch("app.claude_client.client.requests.post")
def test_call_llm_falls_back_on_502(mock_post, mock_sleep):
    from app.claude_client.client import call_llm, FALLBACK_MODELS

    # First model fails twice with 502, second model succeeds
    mock_post.side_effect = [
        _make_response(502, BAD_GATEWAY),
        _make_response(502, BAD_GATEWAY),
        _make_response(200, GOOD_RESPONSE),
    ]

    result = call_llm(system_prompt="sys", messages=[{"role": "user", "content": "hi"}])

    assert result == GOOD_RESPONSE
    # Two failed attempts on model 0, one success on model 1
    assert mock_post.call_count == 3
    # Should have slept once between the two attempts on the first model
    mock_sleep.assert_called_once_with(5)

    # Confirm the successful call used the second fallback model
    successful_call_payload = mock_post.call_args.kwargs["json"]
    assert successful_call_payload["model"] == FALLBACK_MODELS[1]


@patch("time.sleep", return_value=None)
@patch("app.claude_client.client.requests.post")
def test_call_llm_falls_back_on_resource_exhausted(mock_post, mock_sleep):
    from app.claude_client.client import call_llm, FALLBACK_MODELS

    # First model fails twice with 429 ResourceExhausted, second model succeeds
    mock_post.side_effect = [
        _make_response(429, RESOURCE_EXHAUSTED),
        _make_response(429, RESOURCE_EXHAUSTED),
        _make_response(200, GOOD_RESPONSE),
    ]

    result = call_llm(system_prompt="sys", messages=[{"role": "user", "content": "hi"}])

    assert result == GOOD_RESPONSE
    assert mock_post.call_count == 3
    successful_call_payload = mock_post.call_args.kwargs["json"]
    assert successful_call_payload["model"] == FALLBACK_MODELS[1]


@patch("time.sleep", return_value=None)
@patch("app.claude_client.client.requests.post")
def test_call_llm_raises_when_all_models_exhausted(mock_post, mock_sleep):
    from app.claude_client.client import call_llm, FALLBACK_MODELS

    # Every attempt from every model returns 502
    mock_post.return_value = _make_response(502, BAD_GATEWAY)

    with pytest.raises(RuntimeError, match="All models exhausted"):
        call_llm(system_prompt="sys", messages=[{"role": "user", "content": "hi"}])

    # 4 models × 2 attempts each
    assert mock_post.call_count == len(FALLBACK_MODELS) * 2


@patch("app.claude_client.client.requests.post")
def test_call_llm_raises_immediately_on_non_retryable_error(mock_post):
    from app.claude_client.client import call_llm

    auth_error = {"error": {"message": "Invalid API key", "code": 401}}
    mock_post.return_value = _make_response(401, auth_error)

    with pytest.raises(RuntimeError, match="Invalid API key"):
        call_llm(system_prompt="sys", messages=[{"role": "user", "content": "hi"}])

    # Should not retry or fall back
    assert mock_post.call_count == 1


@patch("app.claude_client.client.requests.post")
def test_call_llm_explicit_model_tried_first(mock_post):
    from app.claude_client.client import call_llm

    mock_post.return_value = _make_response(200, GOOD_RESPONSE)

    call_llm(
        system_prompt="sys",
        messages=[{"role": "user", "content": "hi"}],
        model="google/gemma-3-27b-it:free",
    )

    payload = mock_post.call_args.kwargs["json"]
    assert payload["model"] == "google/gemma-3-27b-it:free"
