from io import BytesIO
import json
from urllib.error import URLError

import pytest

from flux.core import analyze
from flux.llm import draft_optional


class FakeClient:
    def __init__(self, payload=None, fail=False):
        self.payload = payload or {"choices": [{"message": {"content": "Review the material movements."}}]}
        self.fail = fail
        self.calls = []

    def open(self, req, timeout):
        self.calls.append((req, timeout))
        if self.fail:
            raise URLError("secret-test-key must not leak")
        return BytesIO(json.dumps(self.payload).encode())


@pytest.fixture
def configured(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "secret-test-key")
    monkeypatch.setenv("OPENAI_MODEL", "test-model")
    monkeypatch.setenv("OPENAI_BASE_URL", "https://api.example.test/v1")


def test_opt_in_payload_is_bounded_and_excludes_notes(data, configured):
    result = analyze(data)
    client = FakeClient()
    assert draft_optional(result, client=client) == "Review the material movements."
    req, timeout = client.calls[0]
    payload = json.loads(req.data)
    rows = json.loads(payload["messages"][1]["content"])
    assert len(rows) == result.material.sum()
    assert "driver" not in rows[0]
    assert timeout == 30
    assert req.full_url == "https://api.example.test/v1/chat/completions"


def test_credentials_required(data, monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    with pytest.raises(ValueError, match="requires"):
        draft_optional(analyze(data))


@pytest.mark.parametrize("url", ["http://untrusted.example/v1", "https://user:pass@api.example/v1", "https://api.example/v1?key=x", "file:///tmp/api"])
def test_endpoint_validation(data, configured, monkeypatch, url):
    monkeypatch.setenv("OPENAI_BASE_URL", url)
    with pytest.raises(ValueError):
        draft_optional(analyze(data), client=FakeClient())


def test_no_material_rows_no_network(data, configured):
    result = analyze(data)
    result["material"] = False
    client = FakeClient()
    assert "No API request" in draft_optional(result, client=client)
    assert not client.calls


@pytest.mark.parametrize("client", [FakeClient(fail=True), FakeClient({"choices": []}),
                                    FakeClient({"choices": [{"message": {"content": None}}]})])
def test_errors_redact_secrets(data, configured, client):
    with pytest.raises(ValueError) as exc:
        draft_optional(analyze(data), client=client)
    assert "secret-test-key" not in str(exc.value)
    assert "Rules analysis remains available" in str(exc.value)
