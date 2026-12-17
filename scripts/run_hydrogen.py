"""One opt-in, free-project-only development run. No application entry point."""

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
from run_groq_feasibility import FROZEN_SHA, fixtures, record

from supportiq.ollama_generation import data_messages
from supportiq.rag_evidence import EvidenceViolation, resolve_claims

URL = "https://generativelanguage.googleapis.com/v1beta/interactions"
REVISION = "2026-05-20"
MODEL = "gemini-4-hydrogen"
OUT = Path("data/processed/hydrogen")
RPM, TPM, RPD = 5, 250_000, 20
REQUEST_SHA = "1884f71fdf5d8adc6f21745c5195ba8c2ec2971097d75145ac96f22c52570e19"


def body_for(data):
    system, user = data_messages(DRAFT, data)
    return {
        "model": MODEL,
        "store": False,
        "stream": False,
        "system_instruction": system["content"],
        "input": user["content"],
        "generation_config": {"thinking_level": "low", "max_output_tokens": COMPLETION},
        "response_format": {
            "type": "text",
            "mime_type": "application/json",
            "schema": DRAFT_ADAPTER.json_schema(),
        },
    }


def freeze(cases):
    bodies = [body_for(data) for _, data, _ in cases]
    encoded = [json.dumps(body, sort_keys=True).encode() for body in bodies]
    if len(bodies) != 16 or any(
        (len(raw) + 256 + COMPLETION) * RPM > TPM for raw in encoded
    ):
        raise StudyStop("allocation_or_token_limit")
    return bodies, sha256(REVISION.encode() + b"\n".join(encoded)).hexdigest()


async def send(client, body):
    raw = bytearray()
    async with (
        asyncio.timeout(DEADLINE),
        client.stream("POST", URL, json=body) as response,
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
    if reply["model"] != MODEL:
        raise StudyStop("model_mismatch")
    usage = reply["usage"]
    prompt, output, total = (
        usage["total_input_tokens"],
        usage["total_output_tokens"],
        usage["total_tokens"],
    )
    thinking = usage.get("total_thought_tokens", 0)
    if (
        any(type(v) is not int or v < 0 for v in (prompt, output, thinking, total))
        or not prompt
        or total < prompt + output + thinking
        or total > TPM // RPM
        or output + thinking > COMPLETION
        or usage.get("total_tool_use_tokens", 0)
    ):
        raise StudyStop("usage_unverified")
    row["metrics"].update(
        prompt_tokens=prompt,
        output_tokens=output,
        reasoning_tokens=thinking,
        total_tokens=total,
    )
    if reply["status"] != "completed" or reply.get("error"):
        raise StudyStop("incomplete_or_blocked")
    steps = reply["steps"]
    if any(s["type"] not in ("thought", "model_output") for s in steps):
        raise StudyStop("unexpected_step")
    (step,) = [s for s in steps if s["type"] == "model_output"]
    (part,) = step["content"]
    if part["type"] != "text" or not output:
        raise StudyStop("missing_text")
    draft = DRAFT_ADAPTER.validate_json(part["text"], strict=True)
    try:
        resolve_claims(tuple(draft.claims), issued, release)
    except EvidenceViolation:
        raise StudyStop("evidence_or_question_rejection") from None
    row.update(status="valid", draft=draft.model_dump(mode="json"))


async def run(client, cases, bodies, release, digest, remaining):
    if not 16 <= remaining <= RPD:
        raise StudyStop("daily_quota_unconfirmed")
    # Exclusive creation leaves unknown outcomes charged, including after a crash.
    OUT.mkdir(parents=True, exist_ok=False)
    path = OUT / "attempts.jsonl"
    record(
        path,
        {
            "model": MODEL,
            "plan": FROZEN_SHA,
            "requests": digest,
            "source": sha256(Path(__file__).read_bytes()).hexdigest(),
            "free_remaining": remaining,
        },
    )
    for i, ((meta, _, issued), body) in enumerate(zip(cases, bodies, strict=True), 1):
        if i > 1:
            await asyncio.sleep(60 / RPM + 1)
        row = {k: meta[k] for k in ("id", "language", "type")}
        record(path, {"started": i, "id": row["id"]})
        start = monotonic()
        row["metrics"] = {}
        try:
            reply = await send(client, body)
            row["metrics"]["seconds"] = round(monotonic() - start, 4)
            decode(reply, row, issued, release)
        except (Exception, asyncio.CancelledError) as exc:
            reason = "unverified_response"
            if isinstance(exc, StudyStop):
                reason = str(exc)
            elif isinstance(exc, asyncio.CancelledError):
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
        print(i, row["metrics"], flush=True)


async def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--verified-free-remaining",
        type=int,
        help="Live only. Confirm the key belongs to the checked free project and supply today's remaining requests.",
    )
    remaining = parser.parse_args().verified_free_remaining
    cases, _, release = fixtures()
    bodies, digest = freeze(cases)
    if digest != REQUEST_SHA:
        raise StudyStop("requests_changed")
    print("Frozen requests", len(cases), digest, flush=True)
    if remaining is None:
        return
    key = provider_key("GEMINI_API_KEY")
    if not key:
        raise StudyStop("missing_key")
    async with http.AsyncClient(
        headers={
            "x-goog-api-key": key,
            "Api-Revision": REVISION,
            "Accept-Encoding": "identity",
        },
        timeout=DEADLINE,
        follow_redirects=False,
        trust_env=False,
    ) as client:
        await run(client, cases, bodies, release, digest, remaining)


if __name__ == "__main__":
    logging.disable(logging.CRITICAL)
    try:
        asyncio.run(main())
    except StudyStop as exc:
        raise SystemExit(str(exc)) from None
    except KeyboardInterrupt:
        raise SystemExit("cancelled") from None
    except FileExistsError:
        raise SystemExit("existing_run") from None
    except Exception:
        raise SystemExit("preflight_or_storage_failure") from None
