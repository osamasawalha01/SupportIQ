"""Profile two evidence budgets against the same local HTTP workload."""

import argparse
import faulthandler
import json
import logging
import os
import subprocess
import sys
from collections import Counter
from contextlib import closing, contextmanager
from hashlib import sha256
from http.client import HTTPConnection
from pathlib import Path
from socket import socket
from threading import Thread
from time import monotonic, perf_counter, sleep

from profile_evidence_mvp import QUERIES, call
from profile_local_generation import gpu_samples

from supportiq.data.dense_baseline import distribution
from supportiq.data.hybrid_retrieval import fuse
from supportiq.data.retrieval_baseline import _peak_process_ram_bytes
from supportiq.data.retrieval_context import pack_context, result_digest
from supportiq.evidence_contracts import EvidenceQuery, EvidenceResult
from supportiq.evidence_service import CANDIDATE_PROFILE, open_evidence_service
from supportiq.rag_evidence import issue_evidence

PORT = 8000


def write(path, value):
    with path.open("x", encoding="utf-8", newline="\n") as stream:
        stream.write(json.dumps(value, indent=2) + "\n")


def serve(profile, output):
    import uvicorn

    from supportiq.evidence_api import create_app

    traces = []

    @contextmanager
    def loader():
        options = {} if profile == "default" else {"profile": profile}
        with open_evidence_service(Path.cwd(), **options) as service:
            service.retriever.record = traces.append
            yield service
        receipts = []
        for trace in traces:
            hits = fuse(
                trace.lexical.hits,
                trace.dense.hits,
                k=service.selected.fusion_k,
                limit=service.selected.candidate_limit,
            )
            ids, _, _ = pack_context(hits, budget=service.evidence_budget)
            issued = issue_evidence(tuple(service.scope[i] for i in ids), service.scope)
            ranks = {hit.chunk.chunk_id: rank for rank, hit in enumerate(hits, 1)}
            receipts.append(
                {
                    "ranking": result_digest(tuple(ranks)),
                    "evidence": [
                        [
                            ref,
                            ranks[chunk.chunk_id],
                            chunk.chunk_id,
                            sha256(chunk.text.encode()).hexdigest(),
                        ]
                        for ref, chunk in issued.items()
                    ],
                }
            )
        write(
            output,
            {
                "profile": profile,
                "budget": service.evidence_budget,
                "peak_working_set_bytes": _peak_process_ram_bytes(),
                "receipts": receipts,
            },
        )

    server = uvicorn.Server(
        uvicorn.Config(
            create_app(loader),
            host="127.0.0.1",
            port=PORT,
            workers=1,
            access_log=False,
            proxy_headers=False,
        )
    )

    def watch_shutdown():
        stop = output.with_suffix(".stop")
        while not stop.exists():
            sleep(0.1)
        server.should_exit = True

    Thread(target=watch_shutdown, daemon=True).start()
    if os.environ.get("SUPPORTIQ_PROFILE_STARTUP_TRACE") == "1":
        faulthandler.dump_traceback_later(25, repeat=True)
    server.run()


def ready(process):
    deadline = monotonic() + 240
    while monotonic() < deadline and process.poll() is None:
        try:
            with closing(HTTPConnection("127.0.0.1", PORT, timeout=2)) as client:
                health = json.loads(call(client, "GET", "/health/ready"))
        except OSError:
            sleep(0.5)
        else:
            if health["status"] != "ready":
                raise RuntimeError("service did not verify readiness")
            return health["release_id"]
    raise RuntimeError("service failed to become ready within 240 seconds")


def run(label, profile, queries, output):
    with socket() as probe:
        probe.settimeout(1)
        if probe.connect_ex(("127.0.0.1", PORT)) == 0:
            raise RuntimeError("the evidence API port is already in use")
    receipt = output / f"{label}-receipts.json"
    env = os.environ | {
        "HF_HUB_OFFLINE": "1",
        "TRANSFORMERS_OFFLINE": "1",
        "HF_HUB_DISABLE_TELEMETRY": "1",
        "LANGSMITH_TRACING": "false",
        "LANGCHAIN_TRACING_V2": "false",
        "OLLAMA_NO_CLOUD": "1",
        "HTTP_PROXY": "http://127.0.0.1:1",
        "HTTPS_PROXY": "http://127.0.0.1:1",
        "ALL_PROXY": "http://127.0.0.1:1",
        "NO_PROXY": "127.0.0.1,localhost",
    }
    env.pop("GROQ_API_KEY", None)
    rows, evidence = [], []
    print(f"Starting {label} ({len(queries)} queries)", flush=True)
    with gpu_samples() as gpu, (output / f"{label}.log").open("xb") as log:
        started = perf_counter()
        with subprocess.Popen(
            [sys.executable, "-B", __file__, str(receipt), "--serve", profile],
            stdin=subprocess.DEVNULL,
            stdout=log,
            stderr=subprocess.STDOUT,
            env=env,
        ) as process:
            try:
                release = ready(process)
                startup_ms = (perf_counter() - started) * 1000
                with closing(HTTPConnection("127.0.0.1", PORT, timeout=12)) as client:
                    for language, query in queries:
                        body = EvidenceQuery(query=query).model_dump_json().encode()
                        start = perf_counter()
                        raw = call(client, "POST", "/v1/evidence/search", body)
                        http_ms = (perf_counter() - start) * 1000
                        result = EvidenceResult.model_validate_json(raw)
                        if result.release_id != release:
                            raise ValueError("API release changed during profiling")
                        evidence.append(
                            [
                                [
                                    item.evidence_id,
                                    item.rank,
                                    item.chunk_id,
                                    sha256(item.excerpt.encode()).hexdigest(),
                                ]
                                for item in result.evidence
                            ]
                        )
                        rows.append(
                            {
                                "language": language,
                                "status": result.status,
                                "http_ms": http_ms,
                                "retrieval_ms": result.retrieval_ms,
                                "payload_bytes": len(raw),
                                "evidence_count": len(result.evidence),
                            }
                        )
            finally:
                receipt.with_suffix(".stop").touch(exist_ok=False)
                try:
                    code = process.wait(timeout=20)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait()
                    raise RuntimeError("API failed to shut down gracefully") from None
            if code:
                raise RuntimeError(f"API exited with code {code}")
    captured = json.loads(receipt.read_bytes())
    if (
        [row["evidence"] for row in captured["receipts"]] != evidence
        or captured["profile"] != profile
        or logging_failure(output / f"{label}.log")
    ):
        raise ValueError("live responses or lifecycle differ from the expected profile")
    info = {
        "profile": profile,
        "budget": captured["budget"],
        "release_id": release,
        "startup_to_readiness_ms": startup_ms,
        "requests": len(rows),
        "languages": dict(Counter(r["language"] for r in rows)),
        "outcomes": dict(Counter(r["status"] for r in rows)),
        "first_http_ms": rows[0]["http_ms"],
        "peak_working_set_bytes": captured["peak_working_set_bytes"],
        "sampled_peak_board_mib": max(used for used, _ in gpu),
        "total_board_mib": gpu[0][1],
        "payload_bytes": distribution([r["payload_bytes"] for r in rows]),
        "evidence_count": distribution([r["evidence_count"] for r in rows]),
    }
    if len(rows) > 1:
        info["warm_http_ms"] = distribution([r["http_ms"] for r in rows[1:]])
        info["warm_retrieval_ms"] = distribution([r["retrieval_ms"] for r in rows[1:]])
    return info, captured["receipts"]


def logging_failure(path):
    log = path.read_bytes()
    return b"shutdown_cleanup_failed" in log or b"startup_unavailable" in log


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--serve", choices=("default", "selected", CANDIDATE_PROFILE))
    parser.add_argument(
        "--verify-default",
        type=Path,
        metavar="CANDIDATE_RECEIPTS",
        help="smoke-test the default against the saved 3,000-token live receipts",
    )
    args = parser.parse_args()
    if args.serve:
        logging.basicConfig(level=logging.INFO)
        serve(args.serve, args.output)
        return
    # Probe the Ollama port without sending a request.
    with socket() as probe:
        probe.settimeout(1)
        if probe.connect_ex(("127.0.0.1", 11434)) == 0:
            raise RuntimeError("stop Ollama before beginning the matched profile")
    args.output.mkdir(parents=True, exist_ok=False)
    queries = [
        (language, query) for language, values in QUERIES.items() for query in values
    ]
    if args.verify_default:
        indices = (0, next(i for i, (lang, _) in enumerate(queries) if lang == "mixed"))
        reference = json.loads(args.verify_default.read_bytes())
        if reference["profile"] != CANDIDATE_PROFILE or reference["budget"] != 3000:
            raise ValueError("expected receipts from the measured 3,000-token profile")
        summary, actual = run(
            "promoted-default", "default", [queries[i] for i in indices], args.output
        )
        if summary["budget"] != 3000 or actual != [
            reference["receipts"][i] for i in indices
        ]:
            raise ValueError("default profile differs from the accepted candidate")
        write(
            args.output / "summary.json",
            summary | {"matched_candidate_receipts": len(indices)},
        )
        return
    baseline, left = run("baseline", "selected", queries, args.output)
    candidate, right = run("candidate", CANDIDATE_PROFILE, queries, args.output)
    if [row["ranking"] for row in left] != [row["ranking"] for row in right]:
        raise ValueError("fused rankings changed between profiles")
    restart, reopened = run(
        "candidate-restart", CANDIDATE_PROFILE, queries[:1], args.output
    )
    rollback, restored = run("baseline-rollback", "selected", queries[:1], args.output)
    if reopened != right[:1] or restored != left[:1]:
        raise ValueError("restart or rollback evidence changed")
    changed = sum(
        a["evidence"] != b["evidence"] for a, b in zip(left, right, strict=True)
    )
    summary = {
        "baseline": baseline,
        "candidate": candidate,
        "candidate_restart": restart,
        "baseline_rollback": rollback,
        "paired_unchanged_rankings": len(left),
        "paired_responses_with_different_evidence": changed,
        "all_live_responses_match_replayed_evidence": True,
    }
    write(args.output / "summary.json", summary)


if __name__ == "__main__":
    main()
