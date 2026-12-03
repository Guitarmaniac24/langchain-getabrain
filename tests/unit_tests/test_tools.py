"""Unit tests for the GetABrain LangChain tools (HTTP mocked, no network)."""

from __future__ import annotations

import json
from typing import Any

import httpx
import pytest
from getabrain import GetABrain

from langchain_getabrain import GetABrainAskTool, GetABrainGetAnswersTool


class FakeApi:
    """A tiny in-memory stand-in for the GetABrain requestor API."""

    def __init__(self, *, answers_after_polls: int = 0, test_mode: bool = False) -> None:
        self.created: list[dict[str, Any]] = []
        self.gets = 0
        self.answers_after_polls = answers_after_polls
        self.test_mode = test_mode
        self.status_code = 201
        self.error_body: dict[str, Any] | None = None

    def handler(self, request: httpx.Request) -> httpx.Response:
        assert request.headers["X-API-Key"] == "gab_k_test"
        assert request.headers["X-API-Secret"] == "gab_s_test"
        if request.method == "POST" and request.url.path.endswith("/requestor/queries"):
            if self.error_body is not None:
                return httpx.Response(self.status_code, json=self.error_body)
            self.created.append(json.loads(request.content))
            return httpx.Response(201, json={"id": "q_1", "status": "active"})
        if request.method == "GET" and request.url.path.endswith("/requestor/queries/q_1"):
            self.gets += 1
            body = self.created[0] if self.created else {"type": "yes_no", "required_responses": 1, "content_data": {}}
            ready = self.gets > self.answers_after_polls
            n = body["required_responses"]
            responses = []
            if ready:
                for i in range(n):
                    if body["type"] == "multiple_choice":
                        data: dict[str, Any] = {"selected_ids": ["2"]}
                    elif body["type"] == "rating_scale":
                        data = {"rating": 4}
                    else:
                        data = {"answer": "yes"}
                    responses.append(
                        {"id": f"r_{i}", "response_data": data, "simulated": self.test_mode}
                    )
            return httpx.Response(
                200,
                json={
                    "id": "q_1",
                    "type": body["type"],
                    "status": "completed" if ready else "active",
                    "required_responses": n,
                    "completed_responses": len(responses),
                    "content_data": body["content_data"],
                    "responses": responses,
                    "test_mode": self.test_mode,
                },
            )
        return httpx.Response(404, json={"error": "not_found", "message": "nope"})


def make_client(api: FakeApi) -> GetABrain:
    return GetABrain(
        api_key="gab_k_test",
        api_secret="gab_s_test",
        transport=httpx.MockTransport(api.handler),
        sleep=lambda _s: None,
    )


def make_ask(api: FakeApi, **kwargs: Any) -> GetABrainAskTool:
    kwargs.setdefault("poll_interval_seconds", 0.0)
    return GetABrainAskTool(client=make_client(api), **kwargs)


def test_yes_no_answered() -> None:
    api = FakeApi()
    out = json.loads(make_ask(api).invoke({"question": "Is the sky blue on a clear day?"}))
    assert out["status"] == "answered"
    assert out["query_id"] == "q_1"
    assert out["answers"] == [{"answer": "yes"}]
    assert out["test_mode"] is False
    assert "notice" not in out
    sent = api.created[0]
    assert sent["type"] == "yes_no"
    assert sent["required_responses"] == 1
    assert sent["content_data"] == {"question": "Is the sky blue on a clear day?"}
    assert "bid_amount_cents" not in sent


def test_multiple_choice_maps_ids_back_to_text() -> None:
    api = FakeApi()
    out = json.loads(
        make_ask(api).invoke(
            {
                "question": "Which name is easier to say?",
                "query_type": "multiple_choice",
                "options": ["Zorblax", "Nimbus"],
                "num_responses": 2,
            }
        )
    )
    assert api.created[0]["content_data"]["options"] == [
        {"id": "1", "text": "Zorblax"},
        {"id": "2", "text": "Nimbus"},
    ]
    assert out["answers_received"] == 2
    assert out["answers"][0]["selected_options"] == ["Nimbus"]


def test_rating_scale_sets_scale() -> None:
    api = FakeApi()
    out = json.loads(
        make_ask(api).invoke({"question": "Rate this tagline", "query_type": "rating_scale"})
    )
    content = api.created[0]["content_data"]
    assert (content["scale_type"], content["scale_min"], content["scale_max"]) == ("1-5", 1, 5)
    assert out["answers"] == [{"rating": 4}]


def test_context_and_speed_are_sent() -> None:
    api = FakeApi()
    make_ask(api, speed="fast").invoke(
        {"question": "Does this read as rude?", "context": "A reply to a customer."}
    )
    assert api.created[0]["content_data"]["context"] == "A reply to a customer."
    assert api.created[0]["speed"] == "fast"


def test_pending_when_wait_runs_out() -> None:
    api = FakeApi(answers_after_polls=10_000)
    out = json.loads(make_ask(api, max_wait_seconds=0).invoke({"question": "Is this funny?"}))
    assert out["status"] == "pending"
    assert out["query_id"] == "q_1"
    assert "getabrain_get_answers" in out["hint"]


def test_get_answers_later() -> None:
    api = FakeApi(answers_after_polls=10_000)
    make_ask(api, max_wait_seconds=0).invoke({"question": "Is this funny?"})
    api.answers_after_polls = 0
    getter = GetABrainGetAnswersTool(client=make_client(api))
    out = json.loads(getter.invoke({"query_id": "q_1"}))
    assert out["status"] == "answered"
    assert out["answers"] == [{"answer": "yes"}]


def test_test_mode_answers_are_marked_simulated() -> None:
    api = FakeApi(test_mode=True)
    out = json.loads(make_ask(api).invoke({"question": "Is this a test?"}))
    assert out["test_mode"] is True
    assert out["answers"][0]["simulated"] is True
    assert "simulated" in out["notice"]


def test_multiple_choice_without_options_is_a_tool_error() -> None:
    api = FakeApi()
    out = make_ask(api).invoke({"question": "Pick one", "query_type": "multiple_choice"})
    assert "at least 2 options" in out
    assert api.created == []


def test_num_responses_cap() -> None:
    api = FakeApi()
    out = make_ask(api, max_responses=3).invoke({"question": "Is it ok?", "num_responses": 4})
    assert "at most 3" in out
    assert api.created == []


def test_api_error_is_returned_to_the_agent() -> None:
    api = FakeApi()
    api.status_code = 402
    api.error_body = {"error": "insufficient_balance", "message": "Balance too low"}
    out = make_ask(api).invoke({"question": "Is it ok?"})
    assert "402" in out and "Balance too low" in out


def test_missing_credentials(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("GETABRAIN_API_KEY", raising=False)
    monkeypatch.delenv("GETABRAIN_API_SECRET", raising=False)
    out = GetABrainAskTool().invoke({"question": "Is it ok?"})
    assert "GETABRAIN_API_KEY" in out


def test_long_and_short_questions_make_valid_titles() -> None:
    api = FakeApi()
    make_ask(api).invoke({"question": "x" * 400})
    make_ask(api).invoke({"question": "Ok?"})
    assert len(api.created[0]["title"]) == 255
    assert 5 <= len(api.created[1]["title"]) <= 255
