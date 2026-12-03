from types import SimpleNamespace

from supportiq.data.retrieval_variants import (
    decompose,
    expansion,
    merge,
    pack_native_cost,
)
from supportiq.retrieval import SearchHit


def hit(ident, tokens=10, *, restricted=False):
    chunk = SimpleNamespace(
        chunk_id=ident,
        estimated_tokens=tokens,
        evidence=SimpleNamespace(requires_additional_evidence=restricted),
    )
    return SearchHit(chunk, 1.0)


def names(ranking):
    return [item.chunk.chunk_id for item in ranking]


def test_expansion_preserves_original_and_matches_complete_terms():
    glossary = {"cache": ["كاش"], "origin server": ["خادم الأصل"]}
    query = "كاش خادم الأصل on EXAMPLE.com CF-Cache-Status 522"
    assert expansion(query, glossary) == query + " cache origin server"
    assert expansion("كاشف خادم", glossary) is None
    assert expansion("cache كاش `خادم الأصل`", glossary) is None


def test_expansion_bounds_terms_and_uses_stable_order():
    glossary = {target: ["مؤقت"] for target in ("ttl", "dns", "cache", "origin")}
    assert expansion("مؤقت", glossary) == "مؤقت cache dns origin"


def test_decomposition_retains_technical_literals_in_both_queries():
    query = "What does error 522 mean for example.com; how should I check the `curl -I` output?"
    left, right = decompose(query)
    assert left.startswith("What does error 522 mean for example.com")
    assert right.startswith("how should I check the `curl -I` output?")
    for clause in left, right:
        assert all(literal in clause for literal in ("522", "example.com", "`curl -I`"))


def test_decomposition_handles_arabic_and_leaves_ambiguous_text_alone():
    assert (
        len(
            decompose(
                "كيف افحص اتصال Cloudflare بالخادم؟ وكيف افحص نوع الخطأ في المتصفح؟"
            )
        )
        == 2
    )
    assert not decompose("What does `curl example.com?a=b` output?")
    assert not decompose("Which domain? Why?")
    assert not decompose(
        "Check the A record? What is the TTL? Which zone contains the record?"
    )


def test_merge_arbitrates_overlap_without_double_counting_and_preserves_noop():
    original = tuple(hit(str(i)) for i in range(20))
    extra = (hit("new"), original[0])
    options = {"k": 60, "weight": 0.82, "limit": 20}
    assert merge(original, [()], **options) is original
    ranked = merge(original, [extra], **options)
    assert names(ranked).count("new") == 1
    assert ranked[0].chunk is original[0].chunk
    assert merge(original, [extra, extra], **options) == ranked


def test_packing_retains_original_order_and_estimated_cap():
    ranked = (hit("anchor"), hit("large", 15), hit("small", 6), hit("other", 3))
    assert pack_native_cost(
        ranked, budget=19, costs={"large": 100, "small": 30, "other": 10}, window=3
    ) == (
        ("anchor", "small", "other"),
        19,
        1,
    )


def test_packing_keeps_restricted_prefix_for_comparable_scoring():
    ranked = (hit("restricted", restricted=True), hit("anchor"), hit("tail"))
    assert pack_native_cost(ranked, budget=20, costs={"tail": 1}, window=3) == (
        ("restricted", "anchor"),
        20,
        1,
    )
    assert pack_native_cost((), budget=20, costs={}, window=3) == ((), 0, 0)
