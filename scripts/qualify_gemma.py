"""One-shot Gemma QAT qualification using the original frozen diagnostic."""

import json
import os
import subprocess
import sys
from datetime import UTC, datetime
from functools import partial
from hashlib import file_digest, sha256
from pathlib import Path
from threading import Event, Thread
from time import monotonic
from typing import Literal

import run_stage351 as base
import stage43_memory_guard as safety

from supportiq.ollama_generation import (
    PORT,
    OllamaGenerator,
    OllamaPin,
    identify,
    loopback,
    parameter_digest,
)

TAG = "gemma4:12b-it-qat"
MANIFEST = "38044be4f923e5a55264ed7df4eaac2676651a905f735197c504045140c02bd3"
OUT = Path("data/processed/gemma-qat")
STAGES = ("metadata", "4096", "8192", "drafts")


class GemmaPin(OllamaPin):
    model: Literal["gemma4:12b-it-qat"]
    quantization: Literal["Q4_0"]


def save(name, record):
    with (OUT / name).open("x", encoding="utf8") as file:
        json.dump(record, file, ensure_ascii=False, indent=2)


def load(name):
    return json.loads((OUT / name).read_bytes())


def check_cache():
    cache = Path.home() / ".ollama/models"
    if os.getenv("OLLAMA_MODELS"):
        raise ValueError("unexpected cache path")
    raw = (
        cache / "manifests/registry.ollama.ai/library/gemma4/12b-it-qat"
    ).read_bytes()
    if (
        sha256(raw).hexdigest() != MANIFEST
        or raw != (OUT / "registry.json").read_bytes()
    ):
        raise ValueError("registry mismatch")
    manifest = json.loads(raw)
    files = {}
    for entry in [manifest["config"], *manifest["layers"]]:
        path = cache / "blobs" / entry["digest"].replace(":", "-")
        with path.open("rb") as stream:
            if (
                path.stat().st_size != entry["size"]
                or file_digest(stream, "sha256").hexdigest() != entry["digest"][7:]
            ):
                raise ValueError("invalid local blob")
        files[entry["mediaType"].split(".")[-1]] = path
    license_text = files["license"].read_text(encoding="utf8")
    if "Apache License" not in license_text or "Version 2.0" not in license_text:
        raise ValueError("license")
    return files


def pin_model(files):
    identity = identify(loopback, monotonic() + 20, model=TAG)
    shown = loopback(PORT, "/api/show", {"model": TAG}, monotonic() + 20)
    params = json.loads(files["params"].read_bytes())
    if (
        identity["digest"] != MANIFEST
        or identity["runtime_version"] != "0.32.9"
        or identity["weights_digest"] != files["model"].name[7:]
        or shown["details"]["family"] != "gemma4"
        or not shown["template"]
        or parameter_digest("\n".join(f"{k} {v}" for k, v in params.items()))
        != identity["parameters_sha256"]
    ):
        raise ValueError("Gemma metadata mismatch")
    return identity


def dispatch(stage, name, context, tag, requests, release):
    if len(requests) != (16 if stage == "drafts" else 1) or context != (
        4096 if stage == "4096" else 8192
    ):
        raise ValueError("unexpected workload")
    files = check_cache()
    with base.watched_server(stage) as log:
        identity = pin_model(files)
        if identity != load("pins.json")["identity"]:
            raise ValueError("identity drift")
        control = json.loads((base.RECORDS / "model-pins.json").read_bytes())["control"]
        model = OllamaGenerator(
            GemmaPin.model_validate(control | identity | {"context_length": context}),
            log,
        )
        for i, (case, lang, request, evidence) in enumerate(requests):
            calls = base.DiagnosticCalls(model)
            row = dict(id=case, language=lang, calls=calls.calls)
            record = f"{stage}-{i:02d}.json"
            (OUT / f"{record}.started").touch(exist_ok=False)
            try:
                draft = calls.call(
                    "draft",
                    base.DRAFT,
                    request.model_dump(mode="json"),
                    base.DRAFT_ADAPTER,
                )
                row["claims"] = [c.model_dump(mode="json") for c in draft.claims]
                if evidence is None:
                    if not draft.claims or any(
                        c.references != ["e1"] for c in draft.claims
                    ):
                        raise ValueError("invalid smoke references")
                else:
                    base.resolve_claims(tuple(draft.claims), evidence, release)
                resident = loopback(PORT, "/api/ps", None, monotonic() + 5)["models"]
                if (
                    len(resident) != 1
                    or resident[0]["digest"] != MANIFEST
                    or resident[0]["context_length"] != context
                ):
                    raise ValueError("unexpected residency")
                row["offload_bytes"] = resident[0]["size"] - resident[0]["size_vram"]
            except Exception as error:
                row["failure"] = type(error).__name__
                raise
            finally:
                save(record, row)
            print(stage, i + 1, calls.calls, flush=True)


def worker(stage):
    base.OUTPUT = OUT
    if stage == "metadata":
        files = check_cache()
        with base.watched_server(stage):
            identity = pin_model(files)
            contract = sha256(
                (
                    base.DRAFT
                    + json.dumps(base.DRAFT_ADAPTER.json_schema(), sort_keys=True)
                ).encode()
            ).hexdigest()
            if (
                contract
                != json.loads((base.RECORDS / "frozen-plan.json").read_bytes())[
                    "draft_contract_sha256"
                ]
            ):
                raise ValueError("instruction or schema changed")
            save(
                "pins.json",
                dict(
                    identity=identity,
                    contract=contract,
                    source=sha256(Path(__file__).read_bytes()).hexdigest(),
                ),
            )
        return
    if sha256(Path(__file__).read_bytes()).hexdigest() != load("pins.json")["source"]:
        raise ValueError("diagnostic changed")
    base.run_model = partial(dispatch, stage)
    if stage == "drafts":
        sys.argv[1:] = ["control", "--context", "8192"]
        base.main()
    else:
        base.smoke(int(stage))


def guarded(stage, *, script=__file__, output=OUT, record=save):
    volume = Path.cwd().drive
    screen = safety.preflight([volume])
    record(stage + "-preflight.json", screen)
    if screen["status"] != "passed":
        raise safety.GuardStop(screen["reason"])
    columns = safety.counters([volume])
    guard = safety.MemoryGuard()
    faults = []
    ready = Event()

    def read(stream):
        try:
            with (output / (stage + "-guard.jsonl")).open("x") as sink:
                for timestamp, tick, sample, _ in safety.read_frames(
                    stream, columns, lambda _: None
                ):
                    safety.validate_frame_time(
                        timestamp, tick, monotonic(), datetime.now(UTC)
                    )
                    print(json.dumps(vars(sample)), file=sink, flush=True)
                    guard.observe(tick, sample, preflight=not ready.is_set())
                    ready.set()
        except Exception as error:
            faults.append(str(error))
        finally:
            ready.set()

    flags = subprocess.CREATE_NO_WINDOW
    monitor = subprocess.Popen(
        safety.collector_command(columns),
        stdout=subprocess.PIPE,
        text=True,
        creationflags=flags,
    )
    reader = Thread(target=read, args=(monitor.stdout,), daemon=True)
    reader.start()
    child = None
    minimum = base.available()
    try:
        if not ready.wait(8) or faults:
            raise safety.GuardStop(str(faults or "missing counters"))
        guard.check_freshness(monotonic())
        child = subprocess.Popen(
            [sys.executable, "-B", script, stage, "worker"],
            creationflags=flags,
            stdin=subprocess.PIPE,
        )
        child.stdin.write(b"guard-ready\n")
        child.stdin.close()
        while True:
            minimum = min(minimum, base.available())
            if faults or not reader.is_alive() or minimum < 2 * base.GIB:
                raise safety.GuardStop(str(faults or f"guard or RAM failure {minimum}"))
            guard.check_freshness(monotonic())
            if child.poll() is not None:
                break
            base.sleep(0.1)
        if child.returncode:
            raise RuntimeError("worker failed")
    finally:
        if child is not None:
            base.kill_tree(child)
        monitor.terminate()
        monitor.wait(5)
        reader.join(2)
        record(stage + "-minimum.json", minimum)
    record(stage + "-passed.json", True)


if __name__ == "__main__":
    stage = sys.argv[1]
    index = STAGES.index(stage)
    if index and not load(STAGES[index - 1] + "-passed.json"):
        raise ValueError("previous gate")
    if sys.argv[2:] == ["worker"]:
        if sys.stdin.readline().strip() != "guard-ready":
            raise ValueError("no active guard")
        worker(stage)
    elif len(sys.argv) == 2:
        if stage == "metadata":
            worker(stage)
            save(stage + "-passed.json", True)
        else:
            guarded(stage)
