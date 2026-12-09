import io
import json
from unittest.mock import patch
from urllib.error import HTTPError

import pytest

from ai.generate import call_llm


def test_call_llm_uses_ollama_chat_json_mode_and_reports_token_counts():
    response = io.BytesIO(json.dumps({
        "message": {"content": '{"tests": []}'},
        "prompt_eval_count": 120,
        "eval_count": 35,
    }).encode("utf-8"))
    messages = [{"role": "user", "content": "Generate test specifications."}]

    with patch("ai.generate.urlopen", return_value=response) as mocked_urlopen:
        content, _latency, tokens = call_llm(
            "qwen2.5-coder:1.5b",
            messages,
            0.2,
            "http://127.0.0.1:11434/",
        )

    request = mocked_urlopen.call_args.args[0]
    request_payload = json.loads(request.data)
    assert request.full_url == "http://127.0.0.1:11434/api/chat"
    assert request_payload["model"] == "qwen2.5-coder:1.5b"
    assert request_payload["format"] == "json"
    assert request_payload["stream"] is False
    assert content == '{"tests": []}'
    assert tokens == {"prompt": 120, "completion": 35}


def test_call_llm_surfaces_ollama_http_errors():
    error_body = io.BytesIO(b'{"error":"model not found"}')
    error = HTTPError(
        "http://127.0.0.1:11434/api/chat",
        404,
        "Not Found",
        None,
        error_body,
    )

    with patch("ai.generate.urlopen", side_effect=error):
        with pytest.raises(RuntimeError, match="HTTP 404.*model not found"):
            call_llm("missing-model", [], 0.2)
