from typing import Any

import pytest
from pydantic import ValidationError

from supportiq.schemas import benchmark as benchmark_schema
from supportiq.schemas.benchmark import BenchmarkDataset, BenchmarkScenario


@pytest.fixture
def scenario_payload() -> dict[str, Any]:
    return {
        "scenario_id": "scenario-01",
        "split": "development",
        "topic": "dns",
        "variants": {
            "en": "Where should I check for an NXDOMAIN error?",
            "msa": "أين أتحقق من سبب خطأ NXDOMAIN؟",
            "ar_jo": "وين أشيّك على سبب خطأ NXDOMAIN؟",
            "ar_en_mixed": "وين أعمل check لخطأ NXDOMAIN؟",
        },
        "rubric": {
            "outcome": "answerable",
            "required_facts": ["Synthetic required fact for testing."],
            "evidence": [
                {
                    "chunk_id": "chunk-01",
                    "canonical_url": "https://developers.cloudflare.com/dns/example/",
                    "source_span": {
                        "source": {
                            "path": "src/content/docs/dns/example.mdx",
                            "commit": "a" * 40,
                            "sha256": "b" * 64,
                        },
                        "start_line": 5,
                        "end_line": 9,
                    },
                },
            ],
        },
    }


def _benchmark_payload(scenarios: list[dict[str, Any]]) -> dict[str, Any]:
    return {
        "schema_version": 1,
        "benchmark_version": "benchmark-v1",
        "corpus_version": "corpus-v1",
        "scenarios": scenarios,
    }


def _validation_errors(
    error: ValidationError,
) -> list[tuple[tuple[str | int, ...], str]]:
    return [(detail["loc"], detail["type"]) for detail in error.errors()]


@pytest.fixture
def rubrics(scenario_payload: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {
        "answerable": scenario_payload["rubric"],
        "clarification": {
            "outcome": "clarification",
            "missing_detail": "Request hostname.",
            "question_goal": "Obtain the affected hostname.",
        },
        "unsupported_in_domain": {
            "outcome": "unsupported_in_domain",
            "missing_evidence": "No documented cause for the synthetic error.",
            "coverage_check": "Synthetic coverage check for testing.",
        },
        "out_of_domain": {
            "outcome": "out_of_domain",
            "scope_boundary": "Outside Cloudflare troubleshooting.",
            "expected_handling": "Explain the support scope.",
        },
    }


def test_one_split_and_all_variants_survive_round_trip(
    scenario_payload: dict[str, Any],
) -> None:
    benchmark = BenchmarkDataset.model_validate(_benchmark_payload([scenario_payload]))
    scenario = benchmark.scenarios[0]

    assert scenario.model_dump(mode="json")["variants"] == scenario_payload["variants"]
    assert (
        BenchmarkDataset.model_validate_json(benchmark.model_dump_json()) == benchmark
    )


@pytest.mark.parametrize("version", [True, 1.0, "1", 2])
def test_schema_version_rejects_invalid_values(
    version: object, scenario_payload: dict[str, Any]
) -> None:
    payload = _benchmark_payload([scenario_payload])
    payload["schema_version"] = version

    with pytest.raises(ValidationError, match="schema_version"):
        BenchmarkDataset.model_validate(payload)


@pytest.mark.parametrize("language", ["en", "msa", "ar_jo", "ar_en_mixed"])
def test_every_prompt_variant_is_required(
    language: str, scenario_payload: dict[str, Any]
) -> None:
    del scenario_payload["variants"][language]

    with pytest.raises(ValidationError) as caught:
        BenchmarkScenario.model_validate(scenario_payload)

    assert _validation_errors(caught.value) == [(("variants", language), "missing")]


def test_variants_cannot_declare_their_own_split(
    scenario_payload: dict[str, Any],
) -> None:
    scenario_payload["variants"]["split"] = "held_out"

    with pytest.raises(ValidationError) as caught:
        BenchmarkScenario.model_validate(scenario_payload)

    assert _validation_errors(caught.value) == [
        (("variants", "split"), "extra_forbidden")
    ]


def test_scenario_rejects_unknown_partition(scenario_payload: dict[str, Any]) -> None:
    scenario_payload["split"] = "test"

    with pytest.raises(ValidationError) as caught:
        BenchmarkScenario.model_validate(scenario_payload)

    assert _validation_errors(caught.value) == [(("split",), "enum")]


def test_dataset_rejects_duplicate_scenario_ids_across_splits(
    scenario_payload: dict[str, Any],
) -> None:
    duplicate = {**scenario_payload, "split": "held_out"}

    with pytest.raises(ValidationError, match="duplicate scenario ID"):
        BenchmarkDataset.model_validate(
            _benchmark_payload([scenario_payload, duplicate])
        )


@pytest.mark.parametrize("field", ["required_facts", "evidence"])
def test_answerable_rubric_requires_facts_and_evidence(
    field: str, scenario_payload: dict[str, Any]
) -> None:
    scenario_payload["rubric"][field] = []

    with pytest.raises(ValidationError) as caught:
        BenchmarkScenario.model_validate(scenario_payload)

    assert _validation_errors(caught.value) == [
        (("rubric", "answerable", field), "too_short")
    ]


@pytest.mark.parametrize(
    ("outcome", "field"),
    [
        ("answerable", "required_facts"),
        ("answerable", "evidence"),
        ("clarification", "missing_detail"),
        ("clarification", "question_goal"),
        ("unsupported_in_domain", "missing_evidence"),
        ("unsupported_in_domain", "coverage_check"),
        ("out_of_domain", "scope_boundary"),
        ("out_of_domain", "expected_handling"),
    ],
)
def test_rubric_requires_fields_for_its_outcome(
    outcome: str,
    field: str,
    scenario_payload: dict[str, Any],
    rubrics: dict[str, dict[str, Any]],
) -> None:
    scenario_payload["rubric"] = rubrics[outcome]
    if outcome == "out_of_domain":
        del scenario_payload["topic"]
    del scenario_payload["rubric"][field]

    with pytest.raises(ValidationError) as caught:
        BenchmarkScenario.model_validate(scenario_payload)

    assert _validation_errors(caught.value) == [(("rubric", outcome, field), "missing")]


def test_in_domain_scenario_requires_a_topic(scenario_payload: dict[str, Any]) -> None:
    del scenario_payload["topic"]

    with pytest.raises(ValidationError, match="in-domain scenarios require a topic"):
        BenchmarkScenario.model_validate(scenario_payload)


def test_out_of_domain_scenario_rejects_in_domain_topic(
    scenario_payload: dict[str, Any],
    rubrics: dict[str, dict[str, Any]],
) -> None:
    scenario_payload["rubric"] = rubrics["out_of_domain"]

    with pytest.raises(ValidationError, match="out-of-domain scenarios must omit"):
        BenchmarkScenario.model_validate(scenario_payload)


@pytest.fixture
def pilot_scenarios(
    scenario_payload: dict[str, Any], rubrics: dict[str, dict[str, Any]]
) -> list[dict[str, Any]]:
    assignments = {
        "development": {
            "answerable": ["dns"] * 3 + ["ssl_tls"] * 3 + ["http"] * 4,
            "clarification": ["dns", "ssl_tls", "http", "http"],
            "unsupported_in_domain": ["dns", "ssl_tls", "http", "http"],
            "out_of_domain": [None, None],
        },
        "held_out": {
            "answerable": ["dns", "dns", "ssl_tls", "ssl_tls", "http"],
            "clarification": ["dns", "ssl_tls"],
            "unsupported_in_domain": ["dns", "ssl_tls"],
            "out_of_domain": [None],
        },
    }
    scenarios = []
    for split, split_assignments in assignments.items():
        for outcome, topics in split_assignments.items():
            for topic in topics:
                scenarios.append(
                    {
                        **scenario_payload,
                        "scenario_id": f"scenario-{len(scenarios) + 1:02}",
                        "split": split,
                        "topic": topic,
                        "rubric": rubrics[outcome],
                    }
                )
    return scenarios


def test_pilot_accepts_approved_distribution(
    pilot_scenarios: list[dict[str, Any]],
) -> None:
    benchmark = BenchmarkDataset.model_validate(_benchmark_payload(pilot_scenarios))

    benchmark.validate_pilot()


def test_pilot_keeps_original_topics_when_global_taxonomy_expands(
    pilot_scenarios: list[dict[str, Any]], monkeypatch: pytest.MonkeyPatch
) -> None:
    benchmark = BenchmarkDataset.model_validate(_benchmark_payload(pilot_scenarios))
    expanded_topics = (*benchmark_schema.Topic, "cdn_and_caching")
    monkeypatch.setattr(benchmark_schema, "Topic", expanded_topics)

    benchmark.validate_pilot()


def test_general_schema_accepts_other_sizes_but_pilot_rejects_them(
    pilot_scenarios: list[dict[str, Any]],
) -> None:
    benchmark = BenchmarkDataset.model_validate(
        _benchmark_payload(pilot_scenarios[:-1])
    )

    with pytest.raises(ValueError, match="held_out pilot outcome counts differ"):
        benchmark.validate_pilot()


def test_pilot_rejects_outcome_drift_with_the_correct_split_size(
    pilot_scenarios: list[dict[str, Any]], rubrics: dict[str, dict[str, Any]]
) -> None:
    pilot_scenarios[0]["rubric"] = rubrics["clarification"]
    benchmark = BenchmarkDataset.model_validate(_benchmark_payload(pilot_scenarios))

    with pytest.raises(
        ValueError, match="development pilot outcome counts differ"
    ) as caught:
        benchmark.validate_pilot()

    assert "answerable=9 (expected 10)" in str(caught.value)
    assert "clarification=5 (expected 4)" in str(caught.value)


def test_pilot_requires_all_topics_in_both_partitions(
    pilot_scenarios: list[dict[str, Any]],
) -> None:
    for scenario in pilot_scenarios:
        if scenario["split"] == "held_out" and scenario["topic"] == "http":
            scenario["topic"] = "dns"
    benchmark = BenchmarkDataset.model_validate(_benchmark_payload(pilot_scenarios))

    with pytest.raises(ValueError, match="held_out pilot is missing topics: http"):
        benchmark.validate_pilot()


def test_pilot_rejects_topic_imbalance_with_valid_splits(
    pilot_scenarios: list[dict[str, Any]],
) -> None:
    pilot_scenarios[0]["topic"] = "http"
    benchmark = BenchmarkDataset.model_validate(_benchmark_payload(pilot_scenarios))

    with pytest.raises(ValueError, match="pilot topic outcome counts differ") as caught:
        benchmark.validate_pilot()

    assert "dns/answerable=4 (expected 5)" in str(caught.value)
    assert "http/answerable=6 (expected 5)" in str(caught.value)
