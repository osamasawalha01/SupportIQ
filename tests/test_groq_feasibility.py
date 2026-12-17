"""Exercise the isolated cloud study without a key, network, or generated files."""

import sys
from argparse import Namespace
from email.utils import formatdate
from pathlib import Path

import httpx2 as http
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import run_groq_feasibility as runner  # noqa: E402
from groq_generation import (  # noqa: E402
    MODELS,
    URL,
    Budget,
    GroqStructured,
    Quota,
    RejectedDraft,
    StudyStop,
    payload,
    quota_snapshot,
    reservation,
)
from groq_resume import resume_queue, writer  # noqa: E402
from run_groq_feasibility import DRAFT_ADAPTER, live, review  # noqa: E402


@pytest.fixture
def request_body():
    return payload(
        MODELS[0],
        "Use only the passage.",
        {"query": "What does orange mean?"},
        DRAFT_ADAPTER,
    )


def response(**choice):
    return {
        "model": MODELS[0],
        "usage": {
            "prompt_tokens": 75,
            "completion_tokens": 70,
            "completion_tokens_details": {"reasoning_tokens": 32},
        },
        "choices": [
            {
                "finish_reason": "stop",
                "message": {
                    "content": '{"claims":[{"text":"The device is warming up.","references":["e1"]}]}'
                },
            }
            | choice
        ],
    }


def execute(request_body, replies, events):
    def handler(request):
        assert str(request.url) == URL
        assert request.method == "POST"
        return replies.pop(0)

    budget = Budget(Quota(30, 20000, 46, 200000), wait=lambda _: None)
    with http.Client(transport=http.MockTransport(handler), trust_env=False) as client:
        return GroqStructured(client, budget, events.append, wait=lambda _: None).call(
            request_body, DRAFT_ADAPTER
        )


def test_strict_request_and_reasoning_usage(request_body):
    assert request_body["max_completion_tokens"] == 2048
    assert request_body["reasoning_effort"] == "low"
    assert request_body["tool_choice"] == "none"
    assert not request_body["stream"] and not request_body["include_reasoning"]
    assert request_body["response_format"]["json_schema"]["strict"]
    assert "tools" not in request_body and "compound_custom" not in request_body
    events = []
    draft, metrics = execute(
        request_body, [http.Response(200, json=response())], events
    )
    assert draft.claims[0].references == ["e1"]
    assert metrics["reasoning_tokens"] == 32
    assert events[0]["tokens"] == reservation(request_body)
    assert events[-1]["outcome"] == "structured"


@pytest.mark.parametrize(
    ("choice", "reason"),
    [
        ({"finish_reason": "length"}, "truncated"),
        ({"message": {"content": '{"claims":[],"extra":0}'}}, "schema_failure"),
        (
            {
                "message": {
                    "content": '{"claims":[]}',
                    "tool_calls": [{"id": "unexpected"}],
                }
            },
            "refused_or_tool",
        ),
    ],
)
def test_model_errors_are_separate_and_unretried(request_body, choice, reason):
    events = []
    with pytest.raises(RejectedDraft, match=reason):
        execute(request_body, [http.Response(200, json=response(**choice))], events)
    assert [r["event"] for r in events] == ["reserve", "attempt"]


def test_bounded_429_retry_and_secret_free_failure(request_body):
    events = []
    replies = [
        http.Response(429, headers={"Retry-After": "1"}),
        http.Response(200, json=response()),
    ]
    execute(request_body, replies, events)
    assert [r["retry"] for r in events if r["event"] == "reserve"] == [False, True]
    with pytest.raises(StudyStop, match="^request_rejected_401$"):
        execute(
            request_body, [http.Response(401, text="private provider error")], events
        )
    assert "private provider error" not in repr(events)


def test_minute_and_day_reservations():
    now = [0]
    budget = Budget(
        Quota(2, 8000, 4, 16000),
        clock=lambda: now[0],
        wait=lambda seconds: now.__setitem__(0, now[0] + seconds),
    )
    assert budget.reserve(7000) == 0
    assert budget.reserve(4000) == pytest.approx(60.05)
    with pytest.raises(StudyStop, match="free_budget_exhausted"):
        budget.reserve(6000)


def test_server_limits_fail_closed(request_body):
    events = []
    _, metrics = execute(
        request_body,
        [
            http.Response(
                200, json=response(), headers={"x-ratelimit-limit-tokens": "8000"}
            )
        ],
        events,
    )
    with pytest.raises(StudyStop, match="provider_limits_below_confirmation"):
        Budget(Quota(30, 20000, 46, 200000)).observe(metrics["quota"])
    assert events[-1]["prompt_tokens"] == 75
    bad = response() | {
        "usage": {"prompt_tokens": reservation(request_body), "completion_tokens": 1}
    }
    with pytest.raises(StudyStop, match="identity_or_budget"):
        execute(request_body, [http.Response(200, json=bad)], events)


@pytest.mark.parametrize(("itpm", "otpm"), [(2999, 2048), (3000, 2047)])
def test_split_quota_rejects_even_with_combined_headroom(itpm, otpm):
    budget = Budget(Quota(30, 8000, 46, 200000, itpm, otpm))
    with pytest.raises(StudyStop, match="free_budget_exhausted"):
        budget.reserve(5048)
    assert budget.charges == []


def test_split_output_window_and_provider_reset():
    now = [0.0]
    budget = Budget(
        Quota(30, 8000, 46, 200000, 7000, 3000),
        clock=lambda: now[0],
        wait=lambda seconds: now.__setitem__(0, now[0] + seconds),
    )
    snapshot = quota_snapshot(
        {
            "x-ratelimit-remaining-tokens": "0",
            "x-ratelimit-reset-tokens": "7.66s",
            "x-ratelimit-reset-requests": "2m59.56s",
            "retry-after": formatdate(1007, usegmt=True),
            "authorization": "not-a-quota-field",
        },
        1000,
    )
    assert snapshot == {
        "remaining_tokens": 0,
        "reset_tokens_seconds": 7.66,
        "reset_requests_seconds": 179.56,
        "retry_after_seconds": 7,
    }
    budget.observe(snapshot)
    assert budget.reserve(3300) == pytest.approx(7.71)
    assert budget.reserve(3300) == pytest.approx(60.05)


@pytest.mark.parametrize(
    ("headers", "reason"),
    [
        (
            {
                "retry-after": "2",
                "x-ratelimit-remaining-tokens": "0",
                "x-ratelimit-reset-tokens": "34s",
            },
            "provider_minute_token_headroom",
        ),
        (
            {
                "retry-after": "2",
                "x-ratelimit-remaining-requests": "0",
                "x-ratelimit-reset-requests": "1h2m",
            },
            "provider_daily_request_limit",
        ),
    ],
)
def test_429_defers_for_the_applicable_reset(request_body, headers, reason):
    events = []
    with pytest.raises(StudyStop, match=reason):
        execute(
            request_body, [http.Response(429, headers=headers, text="private")], events
        )
    assert (
        len(events) == 2
        and events[-1]["resume_after_epoch"] > events[-1]["quota_observed_epoch"] + 30
    )
    assert "private" not in repr(events)


def test_resume_queue_skips_finished_and_preserves_one_per_case_retry():
    model = MODELS[1]
    keys = [
        (model, phase, ident)
        for phase, ident in (
            ("canary", "smoke"),
            ("draft", "done"),
            ("draft", "deferred"),
            ("draft", "new"),
        )
    ]
    schedule = dict(zip(keys, (2250, 4000, 3500, 5000), strict=True))
    events = []
    metrics = {
        "status": 200,
        "seconds": 2,
        "prompt_tokens": 50,
        "completion_tokens": 70,
    }
    for key in keys[:3]:
        _, phase, ident = key
        common = {"model": model, "phase": phase, "retry": False}
        events.append(common | {"event": "reserve", "tokens": schedule[key]})
        result = (
            metrics | {"outcome": "structured"}
            if ident != "deferred"
            else {
                "status": 429,
                "resume_after_epoch": 1234,
            }
        )
        events.append(common | {"event": "attempt"} | result)
    row = {"model": model, "id": "done", "metrics": metrics}
    pending, prior, worst, resume_at = resume_queue(schedule, [row], events)
    assert pending == [(keys[2], 3500, True), (keys[3], 5000, False)]
    assert (len(prior), worst, resume_at) == (3, 13500, 1234)
    with pytest.raises(StudyStop, match="duplicate_or_unknown_result"):
        resume_queue(schedule, [row, row], events)
    with pytest.raises(StudyStop, match="request_outcome_unconfirmed"):
        resume_queue(schedule, [row], events[:-1])
    with pytest.raises(StudyStop, match="successful_response_requires_reconciliation"):
        resume_queue(schedule, [row | {"metrics": metrics | {"seconds": 5}}], events)


def test_single_writer(tmp_path):
    with writer(tmp_path):
        with pytest.raises(StudyStop, match="study_writer_exists"), writer(tmp_path):
            pytest.fail("second writer unexpectedly acquired lock")
    assert not (tmp_path / "writer.lock").exists()


def test_resume_dispatches_only_pending_case(tmp_path, monkeypatch):
    monkeypatch.setattr(runner, "OUT", tmp_path)
    drafts = [
        (
            {"id": ident, "language": "en", "type": "straightforward"},
            {"query": ident},
            {},
        )
        for ident in ("one", "two")
    ]
    jobs = runner.draft_jobs(drafts)
    runner.record(
        tmp_path / "pins.json",
        {
            "settings_sha256": runner.settings()[1],
            "release_id": "test",
            "frozen_sha256": runner.FROZEN_SHA,
        },
    )
    usage, results = (tmp_path / f"drafts{suffix}.jsonl" for suffix in ("-usage", ""))
    for (model, phase, ident), (_, data, _) in jobs.items():
        common = {"model": model, "phase": phase, "retry": False}
        body = payload(model, runner.DRAFT, data, DRAFT_ADAPTER)
        runner.record(usage, common | {"event": "reserve", "tokens": reservation(body)})
        if model == MODELS[1] and ident == "two":
            runner.record(usage, common | {"event": "attempt", "status": 429})
            break
        metrics = {
            "status": 200,
            "seconds": 1,
            "prompt_tokens": 30,
            "completion_tokens": 20,
        }
        runner.record(
            usage, common | metrics | {"event": "attempt", "outcome": "structured"}
        )
        if phase == "draft":
            runner.record(results, {"model": model, "id": ident, "metrics": metrics})
    original_usage, original_results = usage.read_bytes(), results.read_bytes()
    seen = []

    def handler(request):
        import json

        request_body = json.loads(request.content)
        seen.append((request_body["model"], request_body["messages"][-1]["content"]))
        return http.Response(
            200,
            json=response(message={"content": '{"claims":[]}'}) | {"model": MODELS[1]},
        )

    client = http.Client
    monkeypatch.setattr(
        runner.http,
        "Client",
        lambda **kwargs: client(transport=http.MockTransport(handler), **kwargs),
    )
    monkeypatch.setattr(
        runner,
        "Budget",
        lambda *args, **kwargs: Budget(*args, wait=lambda _: None, **kwargs),
    )
    params = Namespace(
        phase="resume", rpm=30, tpm=8000, rpd=1000, tpd=200000, itpm=None, otpm=None
    )
    runner.run_live(params, drafts, (), "test", "synthetic-key")
    runner.run_live(params, drafts, (), "test", "synthetic-key")
    assert seen == [(MODELS[1], '{"query":"two"}')]
    assert usage.read_bytes().startswith(original_usage)
    assert results.read_bytes().startswith(original_results)
    assert runner.read_rows(usage)[-1]["retry"] is True


def test_live_requires_key_and_free_public_confirmation(monkeypatch, tmp_path):
    monkeypatch.setattr("provider_keys.ENV_FILE", tmp_path / ".env")
    args = Namespace(confirm_free_public=False)
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    with pytest.raises(StudyStop, match="groq_key_unavailable"):
        live(args, (), (), "")
    monkeypatch.setenv("GROQ_API_KEY", "synthetic-test-key")
    with pytest.raises(StudyStop, match="free_and_public_preflight_required"):
        live(args, (), (), "")


def test_review_preserves_multi_document_gate_and_paired_cases():
    rows = [
        {
            "id": f"case-{i}",
            "status": "valid",
            "type": "multi_document" if i < 8 else "straightforward",
            "language": "en",
        }
        for i in range(16)
    ]
    rubric = dict.fromkeys(
        ("technical", "complete", "language", "faithful", "citation_support"), True
    )
    labels = {r["id"]: rubric.copy() for r in rows}
    labels["case-0"]["complete"] = False
    baseline = {"control": {"correct_ids": ["case-0", "case-1"]}}
    result = review(MODELS[0], rows, labels, baseline)
    assert result["passed"] and result["multi_document_correct"] == 7
    assert result["paired_local"]["control"]["losses"] == ["case-0"]
    labels["case-5"]["technical"] = False
    assert not review(MODELS[0], rows, labels, baseline)["passed"]
