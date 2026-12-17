"""Isolated Jais 3 Q4_K_M. No product registration or provider fallback."""

import json
import os
import re
import sys
from functools import partial
from hashlib import file_digest, sha256
from pathlib import Path
from time import monotonic
from typing import ClassVar, Literal
from uuid import uuid4

import qualify_gemma as guarded_run
import run_stage351 as base

from supportiq.ollama_generation import (
    PORT,
    OllamaGenerator,
    OllamaPin,
    data_messages,
    identify,
    loopback,
)

ROOT = Path("data/processed/jais-isolated").resolve()
ORIGINAL = ROOT / "qualification"
OUT = ORIGINAL
EXE = ROOT / "ollama.exe"
VERSION = "0.40.22"
WEIGHTS = "a8caa7fecf38d064f216f66d3d59641c1fbefdca9756af0703f4a872ab852eeb"
TAG = "supportiq-jais:q4_k_m"
STAGES = ("import", "4096", "8192", "drafts")
# GGUF no-tools system/user framing, empty low-effort thinking field.
# BOS is inserted by the native tokenizer (tokenizer.ggml.add_bos_token).
TEMPLATE = "{{ range .Messages }}<|ifm|im_start|>{{ .Role }}\n{{ .Content }}<|ifm|im_end|>{{ end }}<|ifm|im_start|>assistant\n<ifm|think_faster>\n</ifm|think_faster>{{ .Response }}"


class Pin(OllamaPin):
    supports_thinking: ClassVar[bool] = False
    model: Literal["supportiq-jais:q4_k_m"]
    quantization: Literal["Q4_K_M"]


def save(name, data):
    with (OUT / name).open("x", encoding="utf8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def record_gate(name, data):
    # A denied preflight never admits a worker or consumes the inference slot.
    if (
        OUT != ORIGINAL
        and name.endswith("-preflight.json")
        and data["status"] != "passed"
    ):
        name = f"{name[:-5]}-blocked-{uuid4().hex}.json"
    save(name, data)


def load(name):
    return json.loads((OUT / name).read_bytes())


def verify(path, expected):
    with path.open("rb") as f:
        if file_digest(f, "sha256").hexdigest() != expected:
            raise ValueError("artifact drift")


def setup():
    verify(
        ROOT / "lib/ollama/llama-server.exe",
        "9b6a73dde64ac8be2d125f7cf21c3cb87aa571a403c684455ac6dd5f69002014",
    )
    verify(EXE, "617acbf666264a4cce56b068280261f3e21eda9cc8983dee124c3a2791c6d00f")
    for k in list(os.environ):
        if k.startswith("OLLAMA_") or k.endswith("_API_KEY"):
            del os.environ[k]
    os.environ.update(
        USERPROFILE=str(ROOT),
        HOME=str(ROOT),
        OLLAMA_MODELS=str(ROOT / "models"),
        OLLAMA_NO_CLOUD="1",
        OLLAMA_HOST=f"127.0.0.1:{PORT}",
    )
    base.OUTPUT = OUT
    OUT.mkdir(exist_ok=True)


def server(stage):
    return base.watched_server(stage, executable=str(EXE), version=VERSION)


def identity():
    shown = loopback(PORT, "/api/show", {"model": TAG}, monotonic() + 20)
    if (
        shown["details"]["family"] != "k2-horizon"
        or sha256(shown["template"].encode()).hexdigest()
        != "a892cd0b0195599f283a8c706787520d9a6747640efb2f4dec4144b0abb62590"
        or TEMPLATE not in shown["modelfile"]
        or shown["details"]["runner"] != "llamacpp"
        or shown["details"]["quantization_level"] != "Q4_K_M"
    ):
        raise ValueError("metadata mismatch")
    info = identify(loopback, monotonic() + 20, model=TAG, supports_thinking=False)
    if (
        info["digest"]
        != "bcf4eeba832b5ba704ab8d3661450fbc6548b6a63c4e1bf4e23f47fad26da4ed"
        or info["weights_digest"] != WEIGHTS
        or info["runtime_version"] != VERSION
    ):
        raise ValueError("pin mismatch")
    return info


def acquire():
    verify(ROOT / "jais.gguf", WEIGHTS)
    blob = ROOT / "models" / "blobs" / ("sha256-" + WEIGHTS)
    blob.parent.mkdir(exist_ok=True, parents=True)
    if not blob.exists():
        os.link(ROOT / "jais.gguf", blob)
    if not blob.samefile(ROOT / "jais.gguf"):
        raise ValueError("wrong cache")
    with server("register"):
        if not loopback(PORT, "/api/tags", None, monotonic() + 10)["models"]:
            result = loopback(
                PORT,
                "/api/create",
                {
                    "model": TAG,
                    "stream": False,
                    "files": {"jais.gguf": "sha256:" + WEIGHTS},
                    "template": TEMPLATE,
                    "parameters": {"stop": ["<|ifm|im_end|>"]},
                },
                monotonic() + 180,
            )
            if result.get("status") != "success":
                raise RuntimeError("import failed")
        info = identity()
        save("identity.json", info)
        print(info)
    save("import-passed.json", True)


class JaisGenerator(OllamaGenerator):
    """Use the exact supplied messages with native no-tools, empty-thinking framing."""

    def _post(self, path, payload, deadline):
        if path != "/api/chat":
            return super()._post(path, payload, deadline)
        messages = payload["messages"]
        if [m["role"] for m in messages] != ["system", "user"] or any(
            re.search(r"<(?:\|ifm\||/?ifm\|)", m["content"]) for m in messages
        ):
            raise ValueError("unsafe template boundary")
        prompt = (
            "".join(
                "<|ifm|im_start|>" + m["role"] + "\n" + m["content"] + "<|ifm|im_end|>"
                for m in messages
            )
            + "<|ifm|im_start|>assistant\n<ifm|think_faster>\n</ifm|think_faster>"
        )
        body = dict(payload, raw=True, prompt=prompt)
        del body["messages"]
        if not payload.get("_debug_render_only"):
            (OUT / self.record).touch(exist_ok=False)
        result = super()._post("/api/generate", body, deadline)
        if payload.get("_debug_render_only"):
            debug = result.get("_debug_info", result.get("debug_info"))
            if not debug or debug.get("rendered_template") != prompt:
                raise ValueError("render mismatch")
            return result
        return result | {
            "message": {
                "role": "assistant",
                "content": result.get("response"),
                "thinking": result.get("thinking"),
                "tool_calls": result.get("tool_calls"),
            }
        }


class ResidentJais(JaisGenerator):
    """Load without generation, then time the original request on the same runner."""

    def preload(self, request, started):
        deadline = started + self.pin.deadline_seconds
        payload = self.request_payload(
            data_messages(base.DRAFT, request.model_dump(mode="json")),
            base.DRAFT_ADAPTER.json_schema(),
        )
        ready = monotonic()
        super()._post("/api/chat", payload | {"_debug_render_only": True}, deadline)
        self.resident_port = self._active_runner(deadline)
        finished = monotonic()
        if finished >= deadline:
            raise TimeoutError("cold start deadline")
        return {
            "cold_total_s": finished - started,
            "daemon_and_identity_s": ready - started,
            "load_render_and_identity_s": finished - ready,
        }

    def _post(self, path, payload, deadline):
        preview = payload.get("_debug_render_only")
        if self._active_runner(deadline) != self.resident_port:
            raise ValueError("resident runner changed")
        started = monotonic()
        try:
            result = super()._post(path, payload, deadline)
        finally:
            self.timing["render_s" if preview else "generate_s"] = monotonic() - started
        if not preview:
            for key in (
                "load_duration",
                "prompt_eval_duration",
                "eval_duration",
                "total_duration",
                "prompt_eval_count",
                "eval_count",
            ):
                value = result.get(key)
                if type(value) is not int or value < 0:
                    raise ValueError("incomplete timing receipt")
                self.timing[key] = value
        return result

    def native_token_count(self, *args, **kwargs):
        started = monotonic()
        count = super().native_token_count(*args, **kwargs)
        self.timing.update(native_tokens=count, tokenizer_s=monotonic() - started)
        return count


def dispatch(stage, name, context, tag, requests, release):
    if len(requests) != (16 if stage == "drafts" else 1) or context != (
        4096 if stage == "4096" else 8192
    ):
        raise ValueError("unexpected workload")
    started = monotonic()
    with server(stage) as log:
        info = identity()
        if info != json.loads((ORIGINAL / "identity.json").read_bytes()):
            raise ValueError("runtime drift")
        control = json.loads((base.RECORDS / "model-pins.json").read_bytes())["control"]
        generator = ResidentJais if OUT != ORIGINAL else JaisGenerator
        model = generator(
            Pin.model_validate(control | info | {"context_length": context}), log
        )
        if isinstance(model, ResidentJais):
            save(stage + "-cold.json", model.preload(requests[0][2], started))
        for i, (case, lang, request, evidence) in enumerate(requests):
            calls = base.DiagnosticCalls(model)
            row = dict(id=case, language=lang, calls=calls.calls)
            if isinstance(model, ResidentJais):
                row["timing"] = model.timing = {}
            model.record = f"{stage}-{i:02d}.started"
            try:
                draft = calls.call(
                    "draft",
                    base.DRAFT,
                    request.model_dump(mode="json"),
                    base.DRAFT_ADAPTER,
                )
                row["claims"] = [c.model_dump(mode="json") for c in draft.claims]
                if evidence is None:
                    if (
                        isinstance(model, ResidentJais)
                        and calls.calls[0]["seconds"] > 30
                    ):
                        raise TimeoutError("warm smoke exceeded the integrated budget")
                    if (
                        not draft.claims
                        or any(c.references != ["e1"] for c in draft.claims)
                        or "warm" not in " ".join(c.text for c in draft.claims).lower()
                    ):
                        raise ValueError("smoke gate failed")
                else:
                    base.resolve_claims(tuple(draft.claims), evidence, release)
                model._active_runner(monotonic() + 5)
            except Exception as error:
                row["failure"] = type(error).__name__
                raise
            finally:
                save(f"{stage}-{i:02d}.json", row)
            print(stage, i + 1, calls.calls, flush=True)


def main():
    global OUT
    if sys.argv[1] == "resident":
        sys.argv.pop(1)
        os.environ["SUPPORTIQ_JAIS_RESIDENT"] = "1"
    if os.getenv("SUPPORTIQ_JAIS_RESIDENT") == "1":
        OUT = ORIGINAL / "resident"
        if sys.argv[1] == "import":
            raise ValueError("reuse registered weights only")
    stage = sys.argv[1]
    index = STAGES.index(stage)
    setup()
    if not index:
        acquire()
        return
    prior = ORIGINAL if index == 1 else OUT
    if (
        json.loads((prior / (STAGES[index - 1] + "-passed.json")).read_bytes())
        is not True
    ):
        raise ValueError("previous gate")
    contract = sha256(
        (
            base.DRAFT + json.dumps(base.DRAFT_ADAPTER.json_schema(), sort_keys=True)
        ).encode()
    ).hexdigest()
    if (
        contract
        != json.loads((base.RECORDS / "frozen-plan.json").read_bytes())[
            "draft_contract_sha256"
        ]
    ):
        raise ValueError("changed contract")
    hashes = {
        Path(path).name: sha256(Path(path).read_bytes()).hexdigest()
        for path in (__file__, base.__file__, guarded_run.__file__)
    }
    if sys.argv[2:] == ["worker"]:
        if (
            sys.stdin.readline().strip() != "guard-ready"
            or load("freeze.json") != hashes
        ):
            raise ValueError("guard or pin failure")
        base.run_model = partial(dispatch, stage)
        if stage == "drafts":
            sys.argv[1:] = ["control", "--context", "8192"]
            base.main()
        else:
            base.smoke(int(stage))
    elif len(sys.argv) == 2:
        if OUT != ORIGINAL and (OUT / (stage + "-preflight.json")).exists():
            raise ValueError("qualification already admitted")
        if stage == "4096" and not (OUT != ORIGINAL and (OUT / "freeze.json").exists()):
            save("freeze.json", hashes)
        if hashes != load("freeze.json"):
            raise ValueError("changed qualification source")
        verify(ROOT / "models/blobs" / ("sha256-" + WEIGHTS), WEIGHTS)
        guarded_run.guarded(stage, script=__file__, output=OUT, record=record_gate)


if __name__ == "__main__":
    main()
