"""Bounded, schema-constrained Groq adapter for the opt-in CLI study."""

import json
import re
from dataclasses import dataclass
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from math import ceil
from time import monotonic, sleep, time

import httpx2 as http
from pydantic import TypeAdapter, ValidationError

from supportiq.generation import InvalidModelResponse, ModelFailure
from supportiq.ollama_generation import data_messages

URL = "https://api.groq.com/openai/v1/chat/completions"
MODELS = ("openai/gpt-oss-120b", "qwen/qwen3.8-27b")
COMPLETION = 2048
MAX_ATTEMPTS = 46
MAX_RETRIES = 4
MAX_BODY = 256 * 1024
DEADLINE = 90
INLINE_RETRY = 30
RESUME_SPACING = 65
_INTERVAL = re.compile(r"(?:(\d+)h)?(?:(\d+)m)?(?:(\d+(?:\.\d+)?)s)?")


def interval(value):
    if not value or len(value) > 32 or (match := _INTERVAL.fullmatch(value)) is None:
        return None
    hours, minutes, seconds = (float(part or 0) for part in match.groups())
    duration = hours * 3600 + minutes * 60 + seconds
    return duration if duration <= 86400 else None


def retry_after(value, now):
    if not value or len(value) > 64:
        return None
    if re.fullmatch(r"[0-9]+(?:\.[0-9]+)?", value):
        duration = float(value)
    else:
        try:
            timestamp = parsedate_to_datetime(value)
            duration = max(
                0, (timestamp - datetime.fromtimestamp(now, UTC)).total_seconds()
            )
        except (ValueError, TypeError, OverflowError):
            return None
    return duration if duration <= 86400 else None


def quota_snapshot(headers, now):
    """Normalize only documented quota headers for the sanitized ledger."""
    result = {}
    for bucket in ("requests", "tokens"):
        for field in ("limit", "remaining"):
            value = headers.get(f"x-ratelimit-{field}-{bucket}", "")
            if re.fullmatch(r"[0-9]{1,12}", value):
                result[f"{field}_{bucket}"] = int(value)
        reset = interval(headers.get(f"x-ratelimit-reset-{bucket}"))
        if reset is not None:
            result[f"reset_{bucket}_seconds"] = reset
    delay = retry_after(headers.get("retry-after"), now)
    if delay is not None:
        result["retry_after_seconds"] = delay
    return result


class StudyStop(ModelFailure):
    """Further calls require operator review."""


class RejectedDraft(InvalidModelResponse):
    def __init__(self, category, metrics):
        super().__init__(category)
        self.metrics = metrics


@dataclass(frozen=True)
class Quota:
    rpm: int
    tpm: int
    rpd: int
    tpd: int
    itpm: int | None = None
    otpm: int | None = None

    def __post_init__(self):
        values = (self.rpm, self.tpm, self.rpd, self.tpd, self.itpm, self.otpm)
        if any(value < 1 for value in values if value is not None):
            raise StudyStop("invalid_free_limits")

    def fits_minute(self, combined, attempts):
        output = attempts * COMPLETION
        return (
            attempts <= self.rpm
            and combined <= self.tpm
            and (self.itpm is None or combined - output <= self.itpm)
            and (self.otpm is None or output <= self.otpm)
        )


class Budget:
    """Reserve both input and output before sending, charging failures in full."""

    def __init__(self, quota, prior=(), *, clock=monotonic, wait=sleep, spacing=0):
        self.quota = quota
        self.charges = list(prior)
        self.recent = []
        self.provider_tokens = None
        self.clock = clock
        self.wait = wait
        self.spacing = spacing
        # Across CLI phases, conservatively treat previous charges as recent.
        self.recent.extend((clock(), tokens) for tokens, _ in prior[-MAX_ATTEMPTS:])

    @property
    def can_retry(self):
        return sum(retry for _, retry in self.charges) < MAX_RETRIES

    def reserve(self, tokens, retry=False):
        quota = self.quota
        if (
            not quota.fits_minute(tokens, 1)
            or len(self.charges) >= min(MAX_ATTEMPTS, quota.rpd)
            or sum(charge for charge, _ in self.charges) + tokens > quota.tpd
            or (retry and not self.can_retry)
        ):
            raise StudyStop("free_budget_exhausted")
        start = self.clock()
        provider_delay = 0
        if self.provider_tokens is not None:
            reset_at, remaining = self.provider_tokens
            if remaining < tokens:
                provider_delay = max(0, reset_at - start)
                if provider_delay > DEADLINE:
                    raise StudyStop("provider_minute_reset_pending")
        if self.recent:
            provider_delay = max(
                provider_delay, self.recent[-1][0] + self.spacing - start
            )
        if provider_delay:
            self.wait(provider_delay)
        start = self.clock()
        self.recent = [item for item in self.recent if start - item[0] < 60]
        for expired in range(len(self.recent) + 1):
            current = self.recent[expired:]
            if quota.fits_minute(sum(t for _, t in current) + tokens, len(current) + 1):
                break
        delay = max(0, self.recent[expired - 1][0] + 60.05 - start) if expired else 0
        if delay:
            self.wait(delay)
        self.recent = current + [(self.clock(), tokens)]
        self.charges.append((tokens, retry))
        return delay + provider_delay

    def observe(self, snapshot):
        limits = (snapshot.get("limit_requests"), snapshot.get("limit_tokens"))
        if any(
            observed is not None and observed < expected
            for observed, expected in zip(
                limits, (self.quota.rpd, self.quota.tpm), strict=True
            )
        ):
            raise StudyStop("provider_limits_below_confirmation")
        available = snapshot.get("remaining_tokens")
        if available is not None:
            self.provider_tokens = (
                self.clock() + snapshot.get("reset_tokens_seconds", 60) + 0.05,
                available,
            )


def payload(model: str, instructions: str, data: dict, adapter: TypeAdapter) -> dict:
    if model not in MODELS:
        raise StudyStop("unapproved_model")
    return {
        "model": model,
        "messages": data_messages(instructions, data),
        "reasoning_effort": "low",
        "include_reasoning": False,
        "temperature": 0.1,
        "n": 1,
        "stream": False,
        "service_tier": "on_demand",
        "tool_choice": "none",
        "max_completion_tokens": COMPLETION,
        "response_format": {
            "type": "json_schema",
            "json_schema": {
                "name": "supportiq_draft",
                "strict": True,
                "schema": adapter.json_schema(),
            },
        },
    }


def reservation(body):
    # Strict response schema is sent out-of-band from messages. Charge the
    # literal message bytes and reserve 128 tokens for provider framing.
    # Compare against reported actual usage and stop if this bound is exceeded.
    return sum(len(m["content"].encode()) for m in body["messages"]) + 128 + COMPLETION


def _integer(value):
    if type(value) is not int or value < 0:
        raise ValueError
    return value


class GroqStructured:
    def __init__(self, client, budget, record, *, wait=sleep):
        self.client = client
        self.budget = budget
        self.record = record
        self.wait = wait

    def call(self, body, adapter, *, resume_retry=False):
        tokens = reservation(body)
        for retry in (True,) if resume_retry else (False, True):
            delay = self.budget.reserve(tokens, retry)
            self.record({"event": "reserve", "tokens": tokens, "retry": retry})
            start = monotonic()
            metrics = {"throttle_seconds": delay, "retry": retry}
            try:
                status, headers, raw = self._send(body, start)
            except http.TimeoutException:
                self._reject("timeout", start, metrics)
            except http.HTTPError:
                self._reject("transport", start, metrics)
            except ValueError:
                self._reject("wire_response", start, metrics)
            metrics["seconds"] = round(monotonic() - start, 4)
            metrics["status"] = status
            now = time()
            snapshot = quota_snapshot(headers, now)
            if snapshot:
                metrics["quota"] = snapshot
                metrics["quota_observed_epoch"] = ceil(now)
            if status == 200:
                return self._decode(raw, body, adapter, metrics, tokens)
            if status in {400, 401, 403, 404, 413, 422} or 300 <= status < 400:
                self.record(
                    metrics | {"event": "attempt", "outcome": "request_rejected"}
                )
                raise StudyStop(f"request_rejected_{status}")
            if status == 429 or status in {500, 502, 503, 504}:
                reason = "provider_failure"
                backoff = snapshot.get("retry_after_seconds", 2)
                if status == 429:
                    daily = snapshot.get("remaining_requests") == 0
                    token_shortage = snapshot.get("remaining_tokens", tokens) < tokens
                    reason = (
                        "provider_daily_request_limit"
                        if daily
                        else "provider_minute_token_headroom"
                        if token_shortage
                        else "provider_rate_limit_unspecified"
                    )
                    reset = snapshot.get(
                        "reset_requests_seconds" if daily else "reset_tokens_seconds"
                    )
                    provider_wait = snapshot.get("retry_after_seconds")
                    if reset is None:
                        reset = (
                            86400
                            if daily
                            else 60
                            if token_shortage or provider_wait is None
                            else 0
                        )
                    backoff = max(provider_wait or 0, reset)
                    metrics["resume_after_epoch"] = ceil(now + backoff + 0.05)
                self.record(metrics | {"event": "attempt", "outcome": reason})
                if (
                    status == 429
                    and not retry
                    and self.budget.can_retry
                    and backoff <= INLINE_RETRY
                    and reason != "provider_daily_request_limit"
                ):
                    self.wait(backoff + 0.05)
                    continue
                if status == 429:
                    raise StudyStop(reason)
                raise StudyStop("provider_outcome_unconfirmed")
            self._reject("provider_failure", start, metrics)
        raise AssertionError("retry loop exhausted")

    def _send(self, body, start):
        chunks = bytearray()
        with self.client.stream("POST", URL, json=body) as response:
            if response.status_code == 200:
                for chunk in response.iter_bytes():
                    if monotonic() - start > DEADLINE:
                        raise http.ReadTimeout("deadline exceeded")
                    chunks.extend(chunk)
                    if len(chunks) > MAX_BODY:
                        raise ValueError
            return response.status_code, response.headers, chunks

    def _reject(self, category, start, metrics):
        metrics = metrics | {"seconds": round(monotonic() - start, 4)}
        self.record(metrics | {"event": "attempt", "outcome": category})
        raise RejectedDraft(category, metrics) from None

    def _decode(self, raw, body, adapter, metrics, reserved):
        try:
            reply = json.loads(raw)
            usage = reply["usage"]
            prompt = _integer(usage["prompt_tokens"])
            completion = _integer(usage["completion_tokens"])
            details = usage.get("completion_tokens_details") or {}
            reasoning = details.get("reasoning_tokens")
            if reasoning is not None and _integer(reasoning) > completion:
                raise ValueError
        except (AttributeError, KeyError, TypeError, ValueError):
            self.record(metrics | {"event": "attempt", "outcome": "usage_unverified"})
            raise StudyStop("usage_unverified") from None
        metrics |= {
            "prompt_tokens": prompt,
            "completion_tokens": completion,
            "reasoning_tokens": reasoning,
        }
        if (
            completion > COMPLETION
            or prompt + COMPLETION > reserved
            or reply.get("model") != body["model"]
        ):
            self.record(metrics | {"event": "attempt", "outcome": "identity_or_budget"})
            raise StudyStop("identity_or_budget")
        reason = "wire_response"
        try:
            (choice,) = reply["choices"]
            finish = choice["finish_reason"]
            reason = "truncated" if finish == "length" else "refused_or_tool"
            message = choice["message"]
            if finish == "stop" and not any(
                message.get(k) for k in ("refusal", "tool_calls", "function_call")
            ):
                reason = "schema_failure"
                draft = adapter.validate_json(message["content"], strict=True)
                self.record(metrics | {"event": "attempt", "outcome": "structured"})
                return draft, metrics
        except (AttributeError, KeyError, TypeError, ValueError, ValidationError):
            pass
        self.record(metrics | {"event": "attempt", "outcome": reason})
        raise RejectedDraft(reason, metrics)
