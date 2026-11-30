# Stage 1.6 chunking, validation, and JSONL export

The build reads the enriched Stage 1.5 bundle, verifies its manifest and checksums, and reconciles each enriched document with its prepared parent. It then emits versioned chunk records in a separate working directory. The existing v1 corpus and benchmark contracts continue to serve their original callers.

## Boundaries and sizing

1. Use the existing Markdown parser to locate headings, paragraphs, lists, fences, tables, and blockquotes. Supplement those ranges with the preserved Cloudflare callouts and literal HTML tables. Read HTML as text.
2. Split first on section boundaries and pack whole blocks toward the target. When a prose block exceeds the soft maximum, choose a nearby sentence, newline, or whitespace boundary and recurse over the two halves. Keep recognized inline code and link spans intact at those cuts.
3. Keep code, tables, callouts, quotations, and list sequences intact even when they exceed the soft maximum. Report the exception with its article and chunk identifiers. An indivisible prose span can also exceed the soft maximum.
4. Within a section, add overlap only when complete prose blocks at the end of the preceding core fit both budgets. Protected content and headings never become overlap. Heading paths provide context without inserting repeated heading text into the excerpt.

The estimate divides the number of Unicode characters by four and rounds up, including punctuation and whitespace. The pilot target of 512, soft maximum of 768, and overlap ceiling of 64 are provisional heuristics. They give a reproducible sizing rule without binding this data stage to a model tokenizer. The report calls out chunks under 64 estimated tokens so later experiments can inspect narrow sections. [Configuration](../config/chunking/cloudflare-pilot.json)

The pilot produced 272 chunks. The median was 141.5 estimated tokens and 48 chunks fell below 64. Keeping section boundaries produces some short passages. A 1,155-token list in the uncached-response guide is the sole oversized exception. No pilot boundary qualified for whole-paragraph overlap, and the overlap fixture verifies that a qualifying boundary preserves the original text and evidence restrictions. [Pilot findings](../reports/chunking/cloudflare-pilot/report.md)

## Record and validation

| Field | Meaning |
| --- | --- |
| `core_range` and `prepared_range` | Zero-based, half-open Unicode character ranges. The core contributes new text. The prepared range includes any prefix borrowed from the preceding core. Concatenating cores in article order reconstructs the prepared article exactly. |
| `heading_path` and `chunk_id` | Heading levels, original labels and prepared line numbers trace section context. The ID hashes article identity, heading content, core text, and a counter for exact repeats. It does not depend on the absolute ordinal or on overlap. |
| `source_map` | Maps the emitted character ranges to pinned, one-based inclusive source line spans. An expanded partial keeps its own path and checksum. A transformed line can map to an entire source span. |
| `inherited` and `local_tags` | Inherited categories, type, and tag labels are article context. Local tags require the complete Stage 1.5 representative quote to appear in the excerpt. Later mentions can exist even when the representative tag is outside the chunk. |
| `evidence` | Carries the complete article policy into every chunk, including an overlapped chunk. Restricted or unreviewed content requires complementary evidence. |

The validator checks unique IDs, contiguous cores, exact text slices, ordered headings, protected structure boundaries, overlap limits, and source and metadata agreement with the verified parent. It uses verified canonical page URLs for published citations. Pinned source ranges retain the precise audit location.

| File | Responsibility |
| --- | --- |
| [Input verifier](../src/supportiq/data/chunk_input.py) | Checks Stage 1.5 checksums, reports and taxonomy, then reconciles with the prepared parent. |
| [Structure planner](../src/supportiq/data/chunk_structure.py) | Locates blocks and heading boundaries, then applies splitting, packing, and overlap. |
| [Chunk contract](../src/supportiq/data/chunk_models.py) | Defines the versioned JSONL record and validates local invariants. |
| [Chunking command](../src/supportiq/data/chunking.py) | Maps exact excerpts and evidence, validates every chunk and publishes the dataset and manifest. |
| [Quality report writer](../src/supportiq/data/chunk_report.py) | Reports sizes, duplicates, categories, exceptions and restricted chunks. |
| [Tests](../tests/test_chunking.py) | Exercise protected blocks, non-ASCII text, overlap, source identity, integrity failures and stable IDs. |

The build uses the existing Python, Pydantic, and Markdown dependencies. It publishes a local working bundle whose manifest is written last. Consumers must verify all artifact checksums. Atomic promotion and a demonstrated rollback remain prerequisites for the expanded retrieval-ready corpus. [Release gate](STAGE_1_4_CONTENT_REVIEW.md#remaining-release-requirement)

## Reproduce

Run from the repository root using the locked environment and the existing Stage 1.5 bundle.

```powershell
$config = 'config/chunking/cloudflare-pilot.json'
$paths = @('data/processed/chunks/cloudflare-pilot', 'reports/chunking/cloudflare-pilot')
uv run --locked --offline python -m supportiq.data.chunking --config $config
if ($LASTEXITCODE -ne 0) { throw 'Chunking failed.' }
$first = Get-ChildItem -Path $paths -File | Get-FileHash -Algorithm SHA256
uv run --locked --offline python -m supportiq.data.chunking --config $config
if ($LASTEXITCODE -ne 0) { throw 'Chunking failed.' }
$second = Get-ChildItem -Path $paths -File | Get-FileHash -Algorithm SHA256
if (Compare-Object $first $second -Property Path, Hash) { throw 'Chunk outputs changed.' }
```

`--locked` requires the checked-in environment and `--offline` keeps both runs local. Matching hashes demonstrate byte-identical outputs. The manifest pins the input, settings, JSONL and report digests. Generated chunks stay under the ignored `data/processed/` directory. [Quality report](../reports/chunking/cloudflare-pilot/report.md)

```powershell
$testTemp = Join-Path ([IO.Path]::GetTempPath()) ('supportiq-chunking-' + [guid]::NewGuid().ToString('N'))
uv run --locked --offline pytest -p no:cacheprovider "--basetemp=$testTemp" tests/test_chunking.py
```

The unique directory avoids pytest temporary-directory reuse on Windows. Use the existing full branch coverage command at closeout. [Branch verification](STAGE_1_4_PREPROCESSING.md#reproduce-and-verify)
