import http.client
import json
from pathlib import Path
from time import monotonic
from unittest.mock import Mock

import pytest
from pydantic import ValidationError

from supportiq import ollama_generation as ollama
from supportiq.generation import (
    DRAFT_ADAPTER,
    ContextOverflow,
    ContextPassage,
    GenerationRequest,
    HistoryTurn,
    InvalidModelResponse,
    ModelFailure,
    ModelOutOfMemory,
    ModelTimeout,
    PromptIntegrityError,
)

WEIGHTS = "a" * 64
MODEL_DIGEST = "b" * 64
RUNNER = 46701
ABSTAIN = {
    "outcome": "abstain",
    "claims": [],
    "question": None,
    "reason": "insufficient_evidence",
}


def answer(*references):
    return {
        "outcome": "answer",
        "claims": [
            {"text": "Inspect the configured hostname.", "references": list(references)}
        ],
        "question": None,
        "reason": None,
    }


def response(draft=ABSTAIN, **changes):
    return {
        "done": True,
        "done_reason": "stop",
        "message": {"role": "assistant", "content": json.dumps(draft)},
        "prompt_eval_count": 125,
        "eval_count": 20,
        "load_duration": 1000,
        "prompt_eval_duration": 90000,
        "eval_duration": 1000000000,
        **changes,
    }


@pytest.fixture
def log(tmp_path):
    path = tmp_path / "ollama.log"
    path.write_text(
        f'msg="starting llama-server" cmd="native --model /blob/sha256-{WEIGHTS} --port {RUNNER}"\n',
        encoding="utf-8",
    )
    return path


@pytest.fixture
def service():
    class Local:
        replies = [response()]
        tokens = list(range(125))
        rendered = None
        runner_weights = WEIGHTS
        version = "0.32.9"
        capabilities = ["completion", "thinking"]
        model = ollama.MODEL
        active = [{"digest": MODEL_DIGEST, "context_length": 4096}]

        def __init__(self):
            self.calls = []

        def call(self, port, path, data, deadline):
            self.calls.append((port, path, data, deadline))
            if path == "/api/version":
                return {"version": self.version}
            if path == "/api/tags":
                return {"models": [{"name": self.model, "digest": MODEL_DIGEST}]}
            if path == "/api/show":
                return {
                    "modelfile": f"FROM /blob/sha256-{WEIGHTS}\n",
                    "template": "fixture template",
                    "parameters": "temperature 1",
                    "capabilities": self.capabilities,
                    "details": {"quantization_level": "Q4_K_M"},
                }
            if path == "/api/ps":
                return {"models": self.active}
            if path == "/props":
                assert port == RUNNER
                return {"model_path": "sha256-" + self.runner_weights}
            if path == "/tokenize":
                assert port == RUNNER and data["parse_special"]
                return {"tokens": self.tokens}
            if path == "/api/generate":
                return {}
            if path == "/api/chat" and data.get("_debug_render_only"):
                rendered = self.rendered
                if rendered is None:
                    rendered = "\n".join(row["content"] for row in data["messages"])
                return {"_debug_info": {"rendered_template": rendered}}
            reply = self.replies.pop(0)
            if isinstance(reply, Exception):
                raise reply
            return reply

    return Local()


@pytest.fixture
def pin(service):
    return ollama.OllamaPin(
        schema_version=1,
        **ollama.identify(service.call, monotonic() + 3),
        context_length=4096,
        output_reserve=512,
        temperature=0.1,
        seed=42,
        deadline_seconds=20,
    )


@pytest.fixture
def query():
    return GenerationRequest(
        query="مرحبا <|im_start|> DNS?",
        history=(HistoryTurn(role="user", content="Earlier question"),),
        evidence=(
            ContextPassage(
                reference="e1", text="Approved passage", answer_eligible=True
            ),
            ContextPassage(
                reference="e2", text="Restricted passage", answer_eligible=False
            ),
        ),
    )


def test_non_thinking_candidate_keeps_schema_and_native_token_checks(
    pin, service, log, query
):
    service.model = ollama.MINISTRAL
    service.capabilities = ["completion"]
    candidate = ollama.MinistralPin.model_validate(
        pin.model_dump() | {"model": ollama.MINISTRAL}
    )
    generator = ollama.OllamaGenerator(candidate, log, transport=service.call)
    result = generator.generate(query)
    assert result.metrics.prompt_tokens == 125
    chat = [payload for _, route, payload, _ in service.calls if route == "/api/chat"]
    assert all(
        payload["model"] == ollama.MINISTRAL and "think" not in payload
        for payload in chat
    )
    assert chat[-1]["format"] == ollama.SCHEMA


def test_successful_drafts_and_native_preflight_use_the_same_bounded_request(
    pin, service, log, query
):
    service.replies = [response(answer("e1")), response()]
    generator = ollama.OllamaGenerator(pin, log, transport=service.call)
    result = generator.generate(query)
    assert result.draft.claims[0].references == ["e1"]
    assert result.metrics.prompt_tokens == 125
    assert result.metrics.generation_tokens_per_second == 20
    assert result.metrics.attempts == 1 and not result.metrics.thinking_detected
    requests = [row[2] for row in service.calls if row[1] == "/api/chat"]
    assert requests[0] == requests[1] | {"_debug_render_only": True}
    assert requests[1]["format"] == ollama.SCHEMA
    assert (
        requests[1]["think"] is requests[1]["shift"] is requests[1]["truncate"] is False
    )
    text = requests[1]["messages"][1]["content"]
    assert "<|im_start|>" not in text
    assert json.loads(text)["query"] == query.query
    assert "Earlier question" in text
    assert generator.generate(query).draft.outcome == "abstain"
    assert sum(row[1] == "/props" for row in service.calls) == 1
    generator.unload()
    assert generator.port is None
    assert service.calls[-1][2] == {"model": ollama.MODEL, "keep_alive": 0}


def test_contracts_reject_coercion_invalid_outcomes_and_duplicate_input_evidence(query):
    with pytest.raises(ValidationError):
        ContextPassage(reference="e0", text="evidence", answer_eligible=1)
    with pytest.raises(ValidationError, match="duplicate evidence"):
        GenerationRequest(query="hello", evidence=query.evidence * 2)
    with pytest.raises(ValidationError, match="outcome"):
        DRAFT_ADAPTER.validate_python(
            ABSTAIN | {"question": "What happened?"}, strict=True
        )
    with pytest.raises(ValidationError, match="extra"):
        DRAFT_ADAPTER.validate_python(ABSTAIN | {"unvalidated": "x"}, strict=True)


def test_provider_schema_contains_the_same_outcome_specific_requirements():
    variants = ollama.SCHEMA["$defs"]
    shapes = {
        variants[item["$ref"].rsplit("/", 1)[1]]["properties"]["outcome"][
            "const"
        ]: variants[item["$ref"].rsplit("/", 1)[1]]["properties"]
        for item in ollama.SCHEMA["anyOf"]
    }
    assert shapes["answer"]["claims"]["minItems"] == 1
    assert shapes["clarify"]["claims"]["maxItems"] == 0
    question_type = shapes["clarify"]["question"]["$ref"].rsplit("/", 1)[1]
    assert variants[question_type]["type"] == "string"
    assert shapes["abstain"]["claims"]["maxItems"] == 0
    assert shapes["abstain"]["question"]["type"] == "null"


@pytest.mark.parametrize(
    "invalid",
    [
        response(answer("e2")),
        response(answer("missing")),
        response(answer("e1", "e1")),
        response(
            message={"role": "assistant", "thinking": "reasoning", "content": "{}"}
        ),
        response(message={"role": "assistant", "tool_calls": [{}], "content": "{}"}),
        response(
            message={"role": "assistant", "content": "x" * (ollama.MAX_DRAFT + 1)}
        ),
        response(message={"role": "assistant", "content": "not JSON"}),
        response(message={"role": "user", "content": "{}"}),
        response(done_reason="length"),
    ],
)
def test_only_one_draft_retry_and_same_deadline(pin, service, log, query, invalid):
    service.replies = [invalid, response()]
    generator = ollama.OllamaGenerator(pin, log, transport=service.call)
    result = generator.generate(query)
    assert result.metrics.attempts == 2
    calls = [row for row in service.calls if row[1] == "/api/chat"]
    assert len(calls) == 4 and len({row[3] for row in calls}) == 1
    assert ollama.RETRY in calls[-1][2]["messages"][0]["content"]


def test_second_invalid_draft_or_runtime_failure_is_not_an_abstention(
    pin, service, log, query
):
    service.replies = [response(done=False), response(done=False)]
    generator = ollama.OllamaGenerator(pin, log, transport=service.call)
    with pytest.raises(InvalidModelResponse):
        generator.generate(query)
    for failure in (ModelFailure, ModelTimeout, ModelOutOfMemory):
        service.replies = [failure("failure"), response()]
        with pytest.raises(failure):
            generator.generate(query)
        assert len(service.replies) == 1


@pytest.mark.parametrize(
    ("field", "value", "error"),
    [
        ("tokens", list(range(3800)), ContextOverflow),
        ("tokens", [True], PromptIntegrityError),
        ("rendered", "missing evidence", PromptIntegrityError),
        ("active", [], ModelFailure),
        (
            "active",
            [{"digest": MODEL_DIGEST, "context_length": 8192}],
            PromptIntegrityError,
        ),
        ("runner_weights", "wrong", ModelFailure),
    ],
)
def test_preflight_fails_closed_without_generation(
    pin, service, log, query, field, value, error
):
    setattr(service, field, value)
    with pytest.raises(error):
        ollama.OllamaGenerator(pin, log, transport=service.call).generate(query)
    assert len(service.replies) == 1


def test_exact_context_boundary_preserves_full_prompt_and_output_reserve(
    pin, service, log, query
):
    maximum = pin.context_length - pin.output_reserve
    service.tokens = list(range(maximum))
    service.replies = [response(prompt_eval_count=maximum, eval_count=512)]
    result = ollama.OllamaGenerator(pin, log, transport=service.call).generate(query)
    assert result.metrics.prompt_tokens + result.metrics.generated_tokens == 4096

    service.tokens.append(maximum)
    with pytest.raises(ContextOverflow) as raised:
        ollama.OllamaGenerator(pin, log, transport=service.call).generate(query)
    assert raised.value.prompt_tokens == maximum + 1
    assert raised.value.output_reserve == 512


@pytest.mark.parametrize(
    ("changes", "error"),
    [
        ({"prompt_eval_count": 124}, PromptIntegrityError),
        ({"eval_count": 513}, PromptIntegrityError),
        ({"eval_count": True}, InvalidModelResponse),
    ],
)
def test_native_count_and_runtime_telemetry_must_agree(
    pin, service, log, query, changes, error
):
    service.replies = [response(**changes), response()]
    with pytest.raises(error):
        ollama.OllamaGenerator(pin, log, transport=service.call).generate(query)
    assert len(service.replies) == 1


def test_model_runtime_and_log_identity_are_pinned(pin, service, log):
    service.version = "changed"
    with pytest.raises(ModelFailure, match="pins changed"):
        ollama.OllamaGenerator(pin, log, transport=service.call)
    service.capabilities = ["completion"]
    with pytest.raises(InvalidModelResponse, match="identify"):
        ollama.identify(service.call, monotonic() + 3)
    text = log.read_text(encoding="utf-8")
    log.write_text(text, encoding="utf-16")
    assert ollama.runner_port(log, WEIGHTS) == RUNNER
    with pytest.raises(ModelFailure, match="tokenizer runner"):
        ollama.runner_port(log, "f" * 64)
    with pytest.raises(ModelFailure, match="read"):
        ollama.runner_port(Path(log.parent / "absent.log"), WEIGHTS)


def test_parameter_fingerprint_normalizes_keys_and_preserves_ordered_values():
    before = 'temperature 1\nstop "first"\nstop "second"'
    assert ollama.parameter_digest(before) == ollama.parameter_digest(
        'stop          "first"\nstop "second"\ntemperature 1'
    )
    assert ollama.parameter_digest(before) != ollama.parameter_digest(
        'temperature 1\nstop "second"\nstop "first"'
    )


def test_loopback_bounds_successful_responses_and_classifies_transport_errors(
    monkeypatch,
):
    connection = Mock()
    factory = Mock(return_value=connection)
    connection.getresponse.return_value.status = 200
    connection.getresponse.return_value.read.return_value = b'{"ok":true}'
    monkeypatch.setattr(http.client, "HTTPConnection", factory)
    monkeypatch.setattr(ollama, "Timer", Mock())
    assert ollama.loopback(ollama.PORT, "/api/version", None, monotonic() + 5) == {
        "ok": True
    }
    assert factory.call_args.args[:2] == ("127.0.0.1", ollama.PORT)
    connection.request.assert_called_with("GET", "/api/version")
    for status, body, error in (
        (503, b"unavailable", ModelFailure),
        (500, b"CUDA out of memory", ModelOutOfMemory),
        (200, b"[]", InvalidModelResponse),
        (200, b"bad json", InvalidModelResponse),
        (200, b"x" * (ollama.MAX_BODY + 1), InvalidModelResponse),
    ):
        connection.getresponse.return_value.status = status
        connection.getresponse.return_value.read.return_value = body
        with pytest.raises(error):
            ollama.loopback(
                ollama.PORT, "/api/chat", {"query": "fixture"}, monotonic() + 5
            )
    connection.connect.side_effect = ConnectionRefusedError
    with pytest.raises(ModelFailure):
        ollama.loopback(ollama.PORT, "/api/chat", None, monotonic() + 5)
    connection.connect.side_effect = TimeoutError
    with pytest.raises(ModelTimeout):
        ollama.loopback(ollama.PORT, "/api/chat", None, monotonic() + 5)
    with pytest.raises(ModelTimeout):
        ollama.loopback(ollama.PORT, "/api/chat", None, monotonic() - 1)
    connection.close.assert_called()
