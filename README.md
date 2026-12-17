# SupportIQ

[![CI status](https://github.com/osamasawalha01/SupportIQ/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/osamasawalha01/SupportIQ/actions/workflows/ci.yml)

**A local-first, bilingual technical support workspace grounded in official Cloudflare documentation.** Adam (آدم) is the assistant in the authenticated workspace. During review he can ask for clarification and show optional references to pinned documentation. Technical generation is disabled. The Admin workspace uses structured feedback, reproducible evaluation, and human review to investigate gaps in support evidence.

[No-install demo](docs/PORTFOLIO_WALKTHROUGH.md) · [Engineering case study](docs/ENGINEERING_CASE_STUDY.md) · [Windows quickstart](QUICKSTART.md) · [Release provenance](docs/PORTFOLIO_RELEASE_PROVENANCE.md)

For the **provisioned v0.2 working tree** on Windows, use the HTTPS commands below. Plain `python start.py` is a standalone, unauthenticated evidence demo without persistent monitoring. Wait for the English and Arabic links. Stop with Ctrl+C. Use `--device cpu` for CPU operation. This requires the built React workspace, verified local retrieval assets and the locked Python runtime. The launcher uses the workspace dense environment when present. Override with `--python PATH` for another provisioned interpreter.

For Admin access, run `python start.py --create-owner` once, supply the [trusted localhost certificate and key](docs/SECURITY.md#local-admin-setup-and-recovery), then use `python start.py --admin`. Add `--monitor` only for a provisioned PostgreSQL installation. The published package retains its own quickstart.

On the **already provisioned owner workstation**, use the private helper from the repository root in PowerShell. It starts the dedicated PostgreSQL cluster and launches both workspaces with monitoring. Keep the helper and its protected configuration outside the repository.

```powershell
.\data\processed\retrieval\.venv-dense\Scripts\python.exe -I -B "$HOME\.supportiq\local_review.py" run
```

For a manually provisioned installation, start PostgreSQL first, complete [local monitoring setup](docs/SECURITY.md#local-admin-setup-and-recovery) and supply the guard key in the server environment. Use the following command **instead of the helper** and enter the database passwords at the private prompts.

```powershell
.\data\processed\retrieval\.venv-dense\Scripts\python.exe -B start.py --admin --monitor
```

After the ready message, open [English chat](https://localhost:8000/en), [Arabic chat](https://localhost:8000/ar), [English administration](https://localhost:8000/en/dashboard) or [Arabic administration](https://localhost:8000/ar/dashboard). One sign-in serves both interfaces. Admin lands on Overview and can open chat or create users in System settings. Give each user a unique temporary password privately. They must change it and sign in again before chatting. History is temporary. Documentation mode remains active. Qualified technical generation and verified answer streaming are outstanding requirements.

![English evidence search showing the Error 522 fixture, source references, and feedback controls](docs/media/portfolio/evidence-en.png)

*React browser fixture using a synthetic support question and seeded evidence. The [walkthrough](docs/PORTFOLIO_WALKTHROUGH.md) includes the Arabic workspace and Admin dashboard.*

## What ships

- **Evidence search.** The isolated evidence demo and FastAPI provide English and Arabic RTL views with source headings, excerpts, attribution, and pinned citations. Streamlit remains a local fallback. Select Auto, CPU, or NVIDIA CUDA at startup and see the effective device in either language.
- **Knowledge intelligence.** A separate CPU-capable Admin dashboard displays verified historical receipts and privacy-guarded operational aggregates. Optional PostgreSQL stores structured feedback. The reviewer workflow groups signals for inspection and requires requested changes to go through human review and the corpus release process.
- **Reproducible AI engineering.** An immutable corpus preserves 152 Cloudflare articles in 1,243 provenance-tracked chunks. The multilingual development benchmark covers 60 scenario groups and 48 families. Offline replay and local MLflow preserve experiment comparisons and failed alternatives.

## Architecture

```mermaid
flowchart LR
    A["Pinned Cloudflare corpus"] --> B["Verify release, model and index"]
    U["English or Arabic question"] --> API["HTTPS sign-in → React chat → local FastAPI"]
    D["Separate evidence demo or Streamlit"] --> R
    B --> R["BM25 + Qwen3 / local Qdrant"]
    API --> R
    R --> P["Depth-20 RRF → whole-chunk packing"]
    P --> C["Adam shows pinned references in documentation mode"]
    P --> E["Separate evidence tool can show eligible excerpts"]
    C -. "Optional structured feedback" .-> DB["PostgreSQL"]
    DB --> O["Admin review and guarded reporting"]
```

Technical generation is disabled in every startup mode. Only monitored startup uses PostgreSQL. Without it, feedback is temporary. Diagnostics are off by default. Benchmark gold is confined to offline evaluation. [System architecture and trust boundaries](docs/ARCHITECTURE.md)

## Results and limits

| Evidence | Measured result |
| --- | --- |
| Development retrieval replay | **99/120 (82.5%)** overall, **69/72 (95.8%)** straightforward, and **30/48 (62.5%)** multi-document complete evidence coverage |
| Budget promotion | Moving from 2,000 to 3,000 estimated tokens recovered **six formulations with zero losses** at fixed rankings |
| Native Windows CPU/CUDA comparison | **200.299 ms CPU** and **126.768 ms CUDA** serial retrieval p95 across 12 requests per device. All 12 paired rankings matched exactly. CUDA peaked at **1,293 MiB board VRAM** |
| Native capacity | **One active search.** A historical disconnected two-client trial recorded 30 successes, 30 explicit busy responses, and zero unexpected failures |
| Diagnostics | 30 disconnected synthetic fixtures passed. A separate observer run qualified TCP and UDP over both loopback IP families. Controlled live DNS/TLS acceptance remains deferred |

Coverage counts all required reference evidence among the 120 answerable formulations in a 240-formulation development replay. Answer generation is disabled, independent benchmark adjudication is pending, and sealed held-out evaluation is deferred. Multi-user capacity remains unverified. The latest bounded fusion and packing experiments produced no adoption candidate. [Evaluation receipt](reports/evaluation/stage-4-2/retrieval-receipt.json) · [Native device measurements](docs/STAGE_7_2_ACCEPTANCE_GATES.md#completed-native-comparison) · [Capacity](docs/STAGE_5_5_NATIVE_RELEASE.md#acceptance-evidence) · [Diagnostics](docs/STAGE_6_4_NATIVE_ACCEPTANCE.md) · [Optimization closeout](docs/RETRIEVAL_OPTIMIZATION_CLOSEOUT.md)

## Run or review

Use the [GitHub walkthrough](docs/PORTFOLIO_WALKTHROUGH.md) without installing anything. The [Windows quickstart](QUICKSTART.md) covers authenticated package and asset setup, device selection, and offline use after provisioning. CPU setup does not require CUDA. The runtime uses no paid service. The verified archives are available in the [published v0.1.0 portfolio preview](https://github.com/osamasawalha01/SupportIQ/releases/tag/v0.1.0).

The restricted portfolio release retains Torch 2.10.0 and Transformers 4.57.6 under a scoped residual-risk decision. Use a trusted private workspace, independently authenticated artifacts, and the pinned local model and index. Arbitrary models, checkpoints, adapters, and remote code are outside the supported workflow. [Eight advisory dispositions](docs/STAGE_7_2_ACCEPTANCE_GATES.md#advisory-dispositions)

## Run the CPU checks

The [CI workflow](.github/workflows/ci.yml) contains the locked Python 3.12.12 and frontend verification commands, including all three 85% pure branch coverage gates. The CPU checks use tracked fixtures and require no model weights or private data. [Reproduction and evidence index](docs/VERIFICATION_INDEX.md) · [Project state](docs/PROJECT_STATE.md) · [Roadmap](docs/ROADMAP.md)

## Licensing

SupportIQ code is [MIT licensed](LICENSE). Cloudflare content and optional models retain their upstream terms. [Third-party notices](THIRD_PARTY_NOTICES.md) · [Cloudflare attribution and transformations](docs/PORTFOLIO_ASSET_ATTRIBUTION.md)
