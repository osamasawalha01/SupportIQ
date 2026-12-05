"""Reconcile append-only study receipts before permitting any resumed request."""

from contextlib import contextmanager
from itertools import zip_longest
from math import ceil

from groq_generation import MAX_ATTEMPTS, MAX_RETRIES, StudyStop


@contextmanager
def writer(directory):
    directory.mkdir(parents=True, exist_ok=True)
    lock = directory / "writer.lock"
    try:
        with lock.open("x", encoding="utf-8"):
            pass
    except FileExistsError:
        raise StudyStop("study_writer_exists") from None
    try:
        yield
    finally:
        lock.unlink()


def resume_queue(schedule, results, events):
    """Return pending jobs only after matching each result to a known response.

    Old receipts lack case IDs. They can be mapped in frozen order only for
    the original sequence of successful responses and explicit 429s.
    """
    ordered = list(schedule)
    saved = {}
    for row in results:
        key = (row["model"], "draft", row["id"])
        if key not in schedule or key in saved:
            raise StudyStop("duplicate_or_unknown_result")
        saved[key] = row

    if any(e["event"] not in {"reserve", "attempt"} for e in events):
        raise StudyStop("unexpected_event")
    used, done, rejected = [], set(), set()
    attempts = iter(events)
    for reserve, attempt in zip_longest(attempts, attempts):
        if (
            reserve is None
            or attempt is None
            or reserve["event"] != "reserve"
            or attempt["event"] != "attempt"
        ):
            raise StudyStop("request_outcome_unconfirmed")
        if len(done) == len(ordered):
            raise StudyStop("unexpected_attempt")
        key = ordered[len(done)]
        retry = key in rejected
        if (
            any(
                (e["model"], e["phase"], e.get("id", key[2])) != key
                or e["retry"] is not retry
                for e in (reserve, attempt)
            )
            or reserve["tokens"] != schedule[key]
        ):
            raise StudyStop("attempt_does_not_match_frozen_schedule")
        used.append((reserve["tokens"], retry))
        if attempt.get("status") == 429:
            if retry:
                raise StudyStop("case_retry_exhausted")
            rejected.add(key)
            continue
        status = attempt.get("status")
        if status != 200:
            raise StudyStop("request_outcome_unconfirmed")
        if key[1] == "draft":
            row = saved.get(key)
            if (
                row is None
                or row["metrics"].get("status") != 200
                or any(
                    row["metrics"].get(field) != attempt.get(field)
                    for field in ("prompt_tokens", "completion_tokens", "seconds")
                )
            ):
                raise StudyStop("successful_response_requires_reconciliation")
        elif attempt.get("outcome") != "structured" or not any(
            item[0] == key[0] for item in saved
        ):
            raise StudyStop("canary_requires_reconciliation")
        done.add(key)

    if saved.keys() - done or any(key[1] != "draft" for key in ordered[len(done) :]):
        raise StudyStop("resume_requires_completed_canaries_and_consistent_results")
    queue = [(key, schedule[key], key in rejected) for key in ordered[len(done) :]]
    retries = MAX_RETRIES - sum(retry for _, retry in used)
    mandatory = sum(retry for _, _, retry in queue)
    if retries < mandatory or len(used) + len(queue) > MAX_ATTEMPTS:
        raise StudyStop("free_budget_exhausted")
    extra = min(retries - mandatory, MAX_ATTEMPTS - len(used) - len(queue))
    retry_costs = sorted(
        (tokens for _, tokens, retry in queue if not retry), reverse=True
    )
    worst = sum(tokens for _, tokens, _ in queue) + sum(retry_costs[:extra])
    resume_at = 0
    if queue and events:
        last = events[-1]
        resume_at = last.get("resume_after_epoch", 0)
        snapshot = last.get("quota", {})
        observed_at = last.get("quota_observed_epoch", 0)
        if observed_at:
            resume_at = max(resume_at, observed_at + 65)
            if snapshot.get("remaining_tokens", queue[0][1]) < queue[0][1]:
                resume_at = max(
                    resume_at,
                    observed_at + ceil(snapshot.get("reset_tokens_seconds", 60)),
                )
            if snapshot.get("remaining_requests") == 0:
                resume_at = max(
                    resume_at,
                    observed_at + ceil(snapshot.get("reset_requests_seconds", 86400)),
                )
    return queue, used, worst, resume_at
