"""Stage 3.5.1 isolated generator feasibility run. No runtime configuration is written."""

import argparse
import csv
import ctypes
import json
import os
import socket
import subprocess
from contextlib import contextmanager
from hashlib import sha256
from pathlib import Path
from threading import Event, Thread
from time import monotonic, sleep
from typing import Literal

from ablate_grounded_interface import QwenControlPin
from diagnose_separated_grounding import DRAFT, DRAFT_ADAPTER, DiagnosticCalls
from profile_grounded_rag import LANGUAGES
from profile_local_generation import PIN

from supportiq.generation import GenerationRequest, TitledPassage
from supportiq.ollama_generation import (
    PORT,
    OllamaGenerator,
    OllamaPin,
    identify,
    loopback,
)
from supportiq.rag_evidence import issue_evidence, passages, resolve_claims

OUTPUT = Path("data/processed/stage3.5.1/reproduction")
RECORDS = Path("reports/generation/stage-3-5-1")
TAG = "qwen3.5:9b-q4_K_M"
MANIFEST = "56671c2ab9385f9cfcb404638e32cd62d88e3501d44822208363c010179a3c90"
WEIGHTS = "02d45dc1cf451ba2475ac33b301c2dd8f985abe4c182ce04a1f2f5bf0260278d"
CONTROL = "500a1f067a9f782620b40bee6f7b0c89e17ae61f686b92c24933e4ca4b2b8b41"
GIB = 1024**3


class ChallengerPin(OllamaPin):
    model: Literal["qwen3.5:9b-q4_K_M"]


class Memory(ctypes.Structure):
    _fields_ = [("length", ctypes.c_uint32), ("load", ctypes.c_uint32)] + [
        (name, ctypes.c_uint64)
        for name in (
            "total",
            "available",
            "page_total",
            "page_available",
            "virtual",
            "virtual_available",
            "extended_virtual",
        )
    ]


def available():
    info = Memory()
    info.length = ctypes.sizeof(info)
    if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(info)):
        raise ctypes.WinError()
    return info.available


def kill_tree(process):
    if process.poll() is None:
        subprocess.run(
            ["taskkill", "/PID", str(process.pid), "/T", "/F"],
            capture_output=True,
            timeout=10,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
        process.wait(timeout=10)


@contextmanager
def watched_server(name, *, executable="ollama", version="0.32.9"):
    if available() < 4 * GIB:
        raise RuntimeError("RAM preflight below 4 GiB")
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", PORT))
    env = os.environ | {
        "OLLAMA_HOST": f"127.0.0.1:{PORT}",
        "OLLAMA_NO_CLOUD": "1",
        "OLLAMA_NUM_PARALLEL": "1",
        "OLLAMA_MAX_LOADED_MODELS": "1",
        "OLLAMA_DEBUG_LOG_REQUESTS": "false",
        "OLLAMA_NOPRUNE": "true",
        "OLLAMA_VULKAN": "false",
        "HTTP_PROXY": "http://127.0.0.1:1",
        "HTTPS_PROXY": "http://127.0.0.1:1",
        "ALL_PROXY": "http://127.0.0.1:1",
        "NO_PROXY": "127.0.0.1,localhost",
    }
    log = OUTPUT / f"{name}-server.log"
    stopped = Event()
    sampling_ready = Event()
    trip = []
    counts = {"input_pages_ps": None, "output_pages_ps": None}
    flags = subprocess.CREATE_NO_WINDOW
    with (
        log.open("xb") as server_log,
        (OUTPUT / f"{name}-resources.jsonl").open(
            "x", encoding="utf-8", newline="\n"
        ) as tracking,
    ):
        process = subprocess.Popen(
            [executable, "serve"],
            env=env,
            stdout=server_log,
            stderr=subprocess.STDOUT,
            creationflags=flags,
        )
        page = subprocess.Popen(
            [
                "typeperf",
                r"\Memory\Pages Input/sec",
                r"\Memory\Pages Output/sec",
                "-si",
                "1",
            ],
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            creationflags=flags,
        )

        def read_pages():
            for fields in csv.reader(page.stdout):
                try:
                    incoming, outgoing = float(fields[1]), float(fields[2])
                except (IndexError, ValueError):
                    continue
                counts.update(input_pages_ps=incoming, output_pages_ps=outgoing)
                sampling_ready.set()

        def watch():
            started = monotonic()
            excessive = 0
            while not stopped.is_set():
                try:
                    ram = available()
                    if ram < GIB:
                        raise RuntimeError("available RAM below 1 GiB")
                    if page.poll() is not None:
                        raise RuntimeError("paging monitor exited")
                    rates = counts.copy()
                    pressure = (rates["output_pages_ps"] or 0) >= 4096 or (
                        ram < 1.5 * GIB and (rates["input_pages_ps"] or 0) >= 8192
                    )
                    excessive = excessive + 1 if pressure else 0
                    if excessive >= 5:
                        raise RuntimeError("sustained excessive paging")
                    gpu = subprocess.check_output(
                        [
                            "nvidia-smi",
                            "--query-gpu=memory.used",
                            "--format=csv,noheader,nounits",
                        ],
                        timeout=4,
                        text=True,
                        creationflags=flags,
                    ).strip()
                    offload = None
                    try:
                        resident = loopback(PORT, "/api/ps", None, monotonic() + 0.4)[
                            "models"
                        ]
                        if resident:
                            offload = resident[0]["size"] - resident[0]["size_vram"]
                    except Exception:
                        # Runner telemetry can be absent during load and unload.
                        pass
                    tracking.write(
                        json.dumps(
                            {
                                "seconds": round(monotonic() - started, 3),
                                "available_bytes": ram,
                                "board_mib": int(gpu),
                                "cpu_offload_bytes": offload,
                                **rates,
                            }
                        )
                        + "\n"
                    )
                    tracking.flush()
                except Exception as error:
                    trip.append(
                        str(error)
                        if isinstance(error, RuntimeError)
                        else type(error).__name__
                    )
                    kill_tree(process)
                    return
                stopped.wait(0.65)

        reader = Thread(target=read_pages, daemon=True)
        watcher = Thread(target=watch, daemon=True)
        reader.start()
        watcher.start()
        try:
            if not sampling_ready.wait(8):
                raise RuntimeError("paging telemetry did not start")
            deadline = monotonic() + 60
            while monotonic() < deadline and process.poll() is None:
                try:
                    identity = loopback(PORT, "/api/version", None, monotonic() + 1)
                except Exception:
                    sleep(0.2)
                    continue
                if (
                    identity["version"] != version
                    or b"Ollama cloud disabled: true" not in log.read_bytes()
                ):
                    raise RuntimeError(
                        "unexpected Ollama runtime or cloud configuration"
                    )
                break
            else:
                raise RuntimeError("dedicated Ollama did not become ready")
            yield log
        finally:
            stopped.set()
            watcher.join(timeout=6)
            kill_tree(process)
            if page.poll() is None:
                page.terminate()
                page.wait(timeout=10)
            reader.join(timeout=1)
            if trip:
                (OUTPUT / f"{name}-abort.txt").write_text(
                    trip[0] + "\n", encoding="utf-8"
                )
                raise RuntimeError(f"Resource abort: {trip[0]}")


def run_model(name, context, tag, requests, release_id):
    with watched_server(name) as log:
        model = identify(loopback, monotonic() + 15, model=tag)
        digest, pin_class = (
            (MANIFEST, ChallengerPin) if tag == TAG else (CONTROL, QwenControlPin)
        )
        if model["digest"] != digest or model["quantization"] != "Q4_K_M":
            raise RuntimeError("installed model differs from the approved identity")
        if tag == TAG and model["weights_digest"] != WEIGHTS:
            raise RuntimeError("installed weight digest differs from approved artifact")
        pin = pin_class.model_validate(
            OllamaPin.model_validate_json(PIN.read_bytes()).model_dump()
            | model
            | {"context_length": context}
        )
        recorded = json.loads((RECORDS / "model-pins.json").read_bytes())
        role = "challenger" if tag == TAG else "control"
        if pin.model_dump(mode="json") != (
            recorded[role] | {"context_length": context}
        ):
            raise RuntimeError(
                "installed model or runtime differs from recorded trial pins"
            )
        generator = OllamaGenerator(pin, log)
        rows = []
        for ident, lang, request, evidence in requests:
            calls = DiagnosticCalls(generator)
            row = {"id": ident, "language": lang}
            try:
                draft = calls.call(
                    "draft", DRAFT, request.model_dump(mode="json"), DRAFT_ADAPTER
                )
                row["claims"] = [
                    claim.model_dump(mode="json") for claim in draft.claims
                ]
                if evidence is None:
                    if not draft.claims or any(
                        claim.references != ["e1"] for claim in draft.claims
                    ):
                        raise ValueError(
                            "smoke draft missing or has an invalid evidence reference"
                        )
                else:
                    resolve_claims(tuple(draft.claims), evidence, release_id)
            except Exception as error:
                row["failure"] = type(error).__name__
                if evidence is None:
                    raise
            row["calls"] = calls.calls
            rows.append(row)
            print(ident, lang, row.get("failure", "valid draft"), flush=True)
        resident = loopback(PORT, "/api/ps", None, monotonic() + 5)["models"]
        path = OUTPUT / f"{name}.json"
        with path.open("x", encoding="utf-8", newline="\n") as stream:
            json.dump(
                {
                    "model": pin.model_dump(mode="json"),
                    "rows": rows,
                    "active_context": resident[0]["context_length"],
                    "cpu_offload_bytes": resident[0]["size"] - resident[0]["size_vram"],
                    "draft_contract_sha256": sha256(
                        (
                            DRAFT
                            + json.dumps(DRAFT_ADAPTER.json_schema(), sort_keys=True)
                        ).encode()
                    ).hexdigest(),
                },
                stream,
                indent=2,
                ensure_ascii=False,
            )
            stream.write("\n")


def smoke(context):
    q = GenerationRequest(
        query="What does an orange status lamp mean in this example?",
        evidence=(
            TitledPassage(
                reference="e1",
                answer_eligible=True,
                title="Device indicator",
                headings=("Status lamps",),
                text="An orange status lamp means the device is warming up.",
            ),
        ),
    )
    run_model(f"smoke-{context}", context, TAG, [("native-smoke", "en", q, None)], "")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("smoke", "challenger", "control"))
    parser.add_argument("--context", type=int, choices=(4096, 8192), required=True)
    args = parser.parse_args()
    OUTPUT.mkdir(parents=True, exist_ok=True)
    if args.mode == "smoke":
        smoke(args.context)
        return
    from diagnose_qwen8b_development import inputs

    partition, bundle, config, selected, selected_bytes, _ = inputs()
    plan_bytes = (RECORDS / "frozen-plan.json").read_bytes()
    summary = json.loads((RECORDS / "summary.json").read_bytes())
    if sha256(plan_bytes).hexdigest() != summary["frozen_plan_sha256"]:
        raise ValueError("frozen selection checksum differs from the trial receipt")
    plan = json.loads(plan_bytes)
    if (
        plan["benchmark_sha256"] != config.benchmark_sha256
        or plan["retrieval_sha256"] != sha256(selected_bytes).hexdigest()
        or plan["release_id"] != selected.release_id
        or plan["draft_contract_sha256"]
        != sha256(
            (DRAFT + json.dumps(DRAFT_ADAPTER.json_schema(), sort_keys=True)).encode()
        ).hexdigest()
    ):
        raise ValueError("frozen selection pins have changed")
    cases = {case.scenario_id: case for case in partition.scenarios}
    scope = {
        chunk.chunk_id: chunk for group in bundle.chunks.values() for chunk in group
    }
    requests = []
    for row in plan["cases"]:
        if "chunks" not in row:
            continue
        query = getattr(cases[row["id"]].variants, row["language"])
        packed = tuple(scope[ident] for ident in row["chunks"])
        evidence = issue_evidence(packed, scope)
        if (
            len(evidence) != len(packed)
            or sum(c.estimated_tokens for c in packed) > selected.estimated_token_budget
        ):
            raise ValueError("frozen evidence no longer complies with policy")
        requests.append(
            (
                row["id"],
                row["language"],
                GenerationRequest(query=query, evidence=passages(evidence)),
                evidence,
            )
        )
    assert len(requests) == 16 and set(r[1] for r in requests) == set(LANGUAGES)
    run_model(
        args.mode,
        args.context,
        TAG if args.mode == "challenger" else "qwen3:latest",
        requests,
        selected.release_id,
    )


if __name__ == "__main__":
    main()
