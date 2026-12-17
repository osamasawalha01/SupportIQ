"""Opt-in development only. One pinned free route and no retries."""

import argparse
import asyncio
import json
import logging
from hashlib import sha256
from pathlib import Path
from time import monotonic

import httpx2 as http
from diagnose_separated_grounding import DRAFT, DRAFT_ADAPTER
from groq_generation import COMPLETION, DEADLINE, MAX_BODY, StudyStop
from provider_keys import provider_key
from pydantic import ValidationError
from run_groq_feasibility import FROZEN_SHA, fixtures, record

from supportiq.ollama_generation import data_messages
from supportiq.rag_evidence import EvidenceViolation, resolve_claims

API = "https://openrouter.ai/api/v1"
MODEL = "google/gemma-4-26b-a4b-it:free"
TAG = "google-ai-studio"
REQUEST_SHA = "473bc01dd1d18478d0fcd71abce5a7ef3c5243a58b276f37a33cac7e661c0f64"
PROVIDER = "Google AI Studio"
OUT = Path("data/processed/openrouter-gemma")
PARAMS = {"max_tokens", "temperature", "reasoning", "response_format"}
SCHEMA = json.dumps(DRAFT_ADAPTER.json_schema(), sort_keys=True, separators=(",", ":"))


def payload(data):
    return {
        "model": MODEL,
        "provider": {
            "only": [TAG],
            "allow_fallbacks": False,
            "require_parameters": True,
            "max_price": {"prompt": 0, "completion": 0, "request": 0},
        },
        "messages": data_messages(
            DRAFT + "\nReturn only JSON matching this schema: " + SCHEMA, data
        ),
        "response_format": {"type": "json_object"},
        "reasoning": {"effort": "low", "exclude": True},
        "temperature": 0.1,
        "max_tokens": COMPLETION,
        "stream": False,
    }


def check_route(data, reserved):
    (route,) = [e for e in data["endpoints"] if e["tag"] == TAG]
    prices = route["pricing"]
    if (
        data["id"] != MODEL
        or route["model_id"] != MODEL
        or route["provider_name"] != PROVIDER
        or route["status"] != 0
        or not {"prompt", "completion"} <= prices.keys()
        or any(str(v) not in {"0", "0.0"} for v in prices.values())
        or not PARAMS.issubset(route["supported_parameters"])
        or route["context_length"] < reserved
        or route["max_completion_tokens"] < COMPLETION
        or (route.get("max_prompt_tokens") or reserved) < reserved - COMPLETION
    ):
        raise StudyStop("route_unverified")


def quota(data):
    daily = data.get("free_model_daily_requests") or {}
    used, limit, left = (daily.get(k) for k in ("used", "limit", "remaining"))
    if (
        data.get("is_free_tier") is not True
        or any(type(v) is not int or v < 0 for v in (used, limit, left))
        or left < 16
        or limit - used != left
    ):
        raise StudyStop("free_quota_unverified")
    return left


async def request(client, path, body=None):
    raw = bytearray()
    async with (
        asyncio.timeout(DEADLINE),
        client.stream(
            "GET" if body is None else "POST", API + path, json=body
        ) as response,
    ):
        if response.status_code == 429:
            raise StudyStop("quota_exhausted")
        if response.status_code != 200:
            raise StudyStop(f"http_{response.status_code}")
        if response.headers.get("content-encoding", "identity") != "identity":
            raise StudyStop("encoded_response")
        async for chunk in response.aiter_bytes():
            if len(raw) + len(chunk) > MAX_BODY:
                raise StudyStop("oversized_response")
            raw.extend(chunk)
    return json.loads(raw)


def decode(reply, row, issued, release):
    if reply.get("error"):
        raise StudyStop("provider_error")
    if reply.get("model") != MODEL or reply.get("provider") != PROVIDER:
        raise StudyStop("identity_unverified")
    usage = reply["usage"]
    if (
        type(usage.get("cost")) not in (float, int)
        or usage["cost"] != 0
        or usage.get("is_byok")
    ):
        raise StudyStop("free_cost_unverified")
    prompt, completion, total = (
        usage[k] for k in ("prompt_tokens", "completion_tokens", "total_tokens")
    )
    thought = (usage.get("completion_tokens_details") or {}).get("reasoning_tokens")
    if (
        any(type(v) is not int or v < 0 for v in (prompt, completion, total))
        or not prompt
        or total != prompt + completion
        or completion > COMPLETION
        or (
            thought is not None
            and (type(thought) is not int or not 0 <= thought <= completion)
        )
    ):
        raise StudyStop("usage_unverified")
    row["metrics"].update(
        prompt_tokens=prompt,
        completion_tokens=completion,
        reasoning_tokens=thought,
        total_tokens=total,
        cost=0,
    )
    (choice,) = reply["choices"]
    if choice.get("error") or choice["finish_reason"] == "error":
        raise StudyStop("provider_error")
    if choice["finish_reason"] != "stop":
        row["status"] = (
            "truncated" if choice["finish_reason"] == "length" else "blocked"
        )
        return
    message = choice["message"]
    if (
        message.get("tool_calls")
        or message.get("function_call")
        or message.get("refusal")
    ):
        raise StudyStop("unexpected_response")
    try:
        draft = DRAFT_ADAPTER.validate_json(message["content"], strict=True)
        resolve_claims(tuple(draft.claims), issued, release)
    except ValidationError:
        row["status"] = "schema_failure"
    except EvidenceViolation:
        row["status"] = "evidence_or_question_rejection"
    else:
        row.update(status="valid", draft=draft.model_dump(mode="json"))


async def run(client, cases, release, live):
    if len(cases) != 16 or OUT.exists():
        raise StudyStop("allocation_or_existing_run")
    bodies = [payload(data) for _, data, _ in cases]
    encoded = [json.dumps(b, sort_keys=True).encode() for b in bodies]
    digest = sha256(b"\n".join(encoded)).hexdigest()
    if digest != REQUEST_SHA:
        raise StudyStop("requests_changed")
    print("Frozen requests", len(cases), digest, flush=True)
    route = await request(client, f"/models/{MODEL}/endpoints")
    check_route(route["data"], max(map(len, encoded)) + 256 + COMPLETION)
    print("Free route verified", flush=True)
    if not live:
        return
    key = provider_key("OPENROUTER_API_KEY")
    if not key:
        raise StudyStop("missing_key")
    client.headers["Authorization"] = "Bearer " + key
    left = quota((await request(client, "/key"))["data"])
    print("Free daily remaining", left, flush=True)
    OUT.mkdir(parents=True, exist_ok=False)
    path = OUT / "attempts.jsonl"
    record(
        path,
        {
            "model": MODEL,
            "provider": TAG,
            "plan": FROZEN_SHA,
            "requests": digest,
            "source": sha256(Path(__file__).read_bytes()).hexdigest(),
            "remaining": left,
        },
    )
    for i, ((meta, _, issued), body) in enumerate(zip(cases, bodies, strict=True), 1):
        if i > 1:
            await asyncio.sleep(4)
        row = {k: meta[k] for k in ("id", "type", "language")}
        record(path, {"started": i, "id": row["id"]})
        start = monotonic()
        row["metrics"] = {}
        try:
            reply = await request(client, "/chat/completions", body)
            row["metrics"]["seconds"] = round(monotonic() - start, 4)
            decode(reply, row, issued, release)
        except (Exception, asyncio.CancelledError) as exc:
            reason = str(exc) if isinstance(exc, StudyStop) else "unverified_response"
            if isinstance(exc, asyncio.CancelledError):
                reason = "cancelled"
            elif isinstance(exc, (TimeoutError, http.HTTPError)):
                reason = "transport_unconfirmed"
            record(
                path,
                {
                    "stopped": i,
                    "reason": reason,
                    "seconds": round(monotonic() - start, 4),
                    "metrics": row["metrics"],
                },
            )
            raise StudyStop(reason) from None
        record(OUT / "drafts.jsonl", row)
        print(i, row["status"], row["metrics"], flush=True)
        if row["status"] == "evidence_or_question_rejection":
            raise StudyStop("evidence_or_question_rejection")


async def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true")
    args = parser.parse_args()
    cases, _, release = fixtures()
    async with http.AsyncClient(
        headers={"Accept-Encoding": "identity"},
        timeout=DEADLINE,
        follow_redirects=False,
        trust_env=False,
    ) as client:
        await run(client, cases, release, args.live)


if __name__ == "__main__":
    logging.disable(logging.CRITICAL)
    try:
        asyncio.run(main())
    except StudyStop as exc:
        raise SystemExit(str(exc)) from None
    except KeyboardInterrupt:
        raise SystemExit("cancelled") from None
    except Exception:
        raise SystemExit("preflight_or_storage_failure") from None
