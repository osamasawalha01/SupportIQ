import pytest

from supportiq.data.mdx_normalize import literal_render_parameters, normalize_lines
from supportiq.data.source_parse import SourceLine
from supportiq.schemas.corpus import SourceFile

_SOURCE = SourceFile(
    path="src/content/docs/dns/normalization-fixture.mdx",
    commit="a" * 40,
    sha256="b" * 64,
)


def test_markdown_and_fenced_code_keep_their_source_lines() -> None:
    lines = (
        SourceLine(text="## Troubleshoot DNS", number=7, kind="markdown"),
        SourceLine(text="", number=8, kind="markdown"),
        SourceLine(text="```mdx", number=9, kind="code"),
        SourceLine(text="  <Render file={example} />  ", number=10, kind="code"),
        SourceLine(text="```", number=11, kind="code"),
        SourceLine(
            text="`<Details>` is an inline code example.", number=12, kind="markdown"
        ),
    )

    mapped, issues = normalize_lines(lines, _SOURCE)

    assert issues == ()
    assert [line.text for line in mapped] == [line.text for line in lines]
    assert [line.source.start_line for line in mapped] == list(range(7, 13))
    assert all(line.source.start_line == line.source.end_line for line in mapped)
    assert all(
        line.source.source == _SOURCE and line.rule == "verbatim" for line in mapped
    )


def _markdown(*texts: str) -> tuple[SourceLine, ...]:
    return tuple(
        SourceLine(text=text, number=number, kind="markdown")
        for number, text in enumerate(texts, 1)
    )


@pytest.mark.parametrize(
    "value",
    [
        "props.input",
        "{ key: call() }",
        '{ key: "one", key: "two" }',
        '{ key: "one" other: "two" }',
        '{ key: "escape\\n" }',
    ],
)
def test_render_parameters_reject_expressions_and_ambiguous_literals(
    value: str,
) -> None:
    with pytest.raises(ValueError, match="Render params"):
        literal_render_parameters(value)


def test_static_template_fields_and_waf_identifiers_preserve_literals() -> None:
    identifier = "abcdef0123456789abcdef0123456789"
    lines = _markdown(
        "<a href={props.href}>Open `QUIC` guide</a> for <code>{props.error}</code>.",
        f'<RuleID id="{identifier}" /> requires <Type text="Array<String>" />.',
        "Use {props.error} as the troubleshooting key.",
    )
    mapped, issues = normalize_lines(
        lines,
        _SOURCE,
        extended=True,
        parameters=literal_render_parameters(
            '{href:"/guide/#quic",error:"ERR_EXACT",}'
        ),
    )
    assert [line.text for line in mapped] == [
        "[Open `QUIC` guide](https://developers.cloudflare.com/guide/#quic) for `ERR_EXACT`.",
        f"`{identifier}` requires `Array<String>`.",
        "Use ERR_EXACT as the troubleshooting key.",
    ]
    assert not issues
    assert [line.source.start_line for line in mapped] == [1, 2, 3]


def test_unsafe_parameter_link_is_not_materialized() -> None:
    mapped, issues = normalize_lines(
        _markdown("<a href={props.href}>User guide</a>"),
        _SOURCE,
        extended=True,
        parameters={"href": "javascript:alert(1)"},
    )
    assert "User guide" in mapped[0].text
    assert "javascript:" not in mapped[0].text
    assert issues and all(issue.disposition == "review_required" for issue in issues)


def test_extended_tables_preserve_escaped_identifiers_and_flag_active_markup() -> None:
    table = (
        "| Cipher | Detail |",
        "| --- | --- |",
        r"| TLS 1.3<br /> | \{0x13,0x01} |",
    )
    lines, issues = normalize_lines(_markdown(*table), _SOURCE, extended=True)
    assert tuple(line.text for line in lines) == table
    assert [(issue.kind, issue.disposition) for issue in issues] == [
        ("markdown_table", "retained")
    ]
    _, risks = normalize_lines(
        _markdown(*table[:2], "| active | <script>example()</script> |"),
        _SOURCE,
        extended=True,
    )
    assert risks[0].disposition == "review_required"


def test_expanded_api_example_preserves_form_without_generating_client_code() -> None:
    source = _markdown(
        '<APIRequest path="/zones/{zone_id}/dns_records/import" method="POST" form={{file:"@fixture.txt"}} code={{mark:[2,3]}} />'
    )
    lines, issues = normalize_lines(source, _SOURCE, extended=True)
    text = "\n".join(line.text for line in lines)
    assert 'file:"@fixture.txt"' in text
    assert "**Request form as written**" in text
    assert "mark:[2,3]" not in text
    assert [issue.disposition for issue in issues] == ["excluded"]


def test_comments_and_imports_are_removed_without_losing_prose() -> None:
    lines = _markdown(
        "import {",
        "  Details, Render,",
        '} from "~/components";',
        "",
        "A DNS check <!-- hidden editorial note --> preserves the source text.",
        "{/* A JSX comment extends",
        "over two lines. */}",
        "The next line still cites line eight.",
    )

    mapped, issues = normalize_lines(lines, _SOURCE)

    assert issues == ()
    assert [
        (item.text, item.source.start_line, item.source.end_line) for item in mapped
    ] == [
        ("", 1, 3),
        ("", 4, 4),
        ("A DNS check  preserves the source text.", 5, 5),
        ("", 6, 7),
        ("The next line still cites line eight.", 8, 8),
    ]


def test_multiline_render_is_reserved_for_partial_resolution() -> None:
    lines = _markdown(
        "<Render",
        '  product="dns"',
        '  file="sample"',
        '  params={{ example: "<Unknown />" }}',
        "/>",
    )

    mapped, issues = normalize_lines(lines, _SOURCE)

    assert issues == ()
    assert [line.text for line in mapped] == [line.text for line in lines]
    assert [line.source.start_line for line in mapped] == list(range(1, 6))


def test_wrappers_keep_panel_labels_and_troubleshooting_body() -> None:
    lines = _markdown(
        "## Set HSTS",
        '<Details header="Example"><Steps>',
        "1. Inspect the origin response.",
        '<Tabs syncKey="dashAPI"><TabItem label="Dashboard">',
        '<DashButton url="/?to=/:account/:zone/ssl-tls/edge-certificates" />',
        '</TabItem><TabItem label="API">',
        ":::caution",
        "Check the prerequisites.",
        ":::",
        "<Example>Keep <strong>this</strong> body.</Example>",
        "</TabItem></Tabs></Steps></Details>",
        "<br />",
    )

    mapped, issues = normalize_lines(lines, _SOURCE)

    assert issues == ()
    by_line = [(line.text, line.source.start_line) for line in mapped if line.text]
    assert by_line == [
        ("## Set HSTS", 1),
        ("**Example**", 2),
        ("1. Inspect the origin response.", 3),
        ("**Dashboard**", 4),
        (
            "[Open Cloudflare dashboard](https://dash.cloudflare.com/?to=/:account/:zone/ssl-tls/edge-certificates)",
            5,
        ),
        ("**API**", 6),
        (":::caution", 7),
        ("Check the prerequisites.", 8),
        (":::", 9),
        ("Keep **this** body.", 10),
    ]


def test_api_request_preserves_only_literal_inputs_with_multiline_source_span() -> None:
    lines = (
        SourceLine(number=33, text="<APIRequest", kind="markdown"),
        SourceLine(
            number=34,
            text='\tpath="/zones/{zone_id}/settings/{setting_id}"',
            kind="code",
        ),
        SourceLine(number=35, text='\tmethod="PATCH"', kind="code"),
        SourceLine(
            number=36, text='\tjson={{ value: "custom", enabled: true }}', kind="code"
        ),
        SourceLine(number=37, text="\tparameters={{", kind="code"),
        SourceLine(
            number=38, text='\t\tsetting_id: "ssl_automatic_mode",', kind="code"
        ),
        SourceLine(number=39, text="\t}}", kind="code"),
        SourceLine(number=40, text="/>", kind="markdown"),
        SourceLine(number=41, text="Review the API response.", kind="markdown"),
    )

    mapped, issues = normalize_lines(lines, _SOURCE)

    assert [line.text for line in mapped] == [
        "**API request** `PATCH /zones/{zone_id}/settings/{setting_id}`",
        "",
        "**Request body as written**",
        "",
        "```text",
        '{ value: "custom", enabled: true }',
        "```",
        "",
        "**Request parameters as written**",
        "",
        "```text",
        "{",
        '\t\tsetting_id: "ssl_automatic_mode",',
        "\t}",
        "```",
        "Review the API response.",
    ]
    assert mapped[0].source.start_line == 33
    assert mapped[0].source.end_line == 40
    assert all(line.source == mapped[0].source for line in mapped[:-1])
    assert mapped[-1].source.start_line == 41
    assert [(issue.kind, issue.disposition, issue.source) for issue in issues] == [
        ("APIRequest", "excluded", mapped[0].source)
    ]


def test_dynamic_input_and_untrusted_dashboard_target_need_review() -> None:
    lines = _markdown(
        '<APIRequest path="/zones/{zone_id}/dnssec" method="DELETE" json={getBody()} />',
        '<DashButton url="//example.test/unsafe" />',
        "This choice may depend on {selectedPlan}.",
    )

    mapped, issues = normalize_lines(lines, _SOURCE)

    assert [line.text for line in mapped] == [
        "**API request** `DELETE /zones/{zone_id}/dnssec`",
        "",
        "This choice may depend on .",
    ]
    assert [
        (item.kind, item.disposition, item.source.start_line) for item in issues
    ] == [
        ("APIRequest", "review_required", 1),
        ("DashButton", "review_required", 2),
        ("expression", "review_required", 3),
    ]


def test_glossary_links_media_and_generated_navigation_keep_reviewer_sources() -> None:
    lines = _markdown(
        'All <GlossaryTooltip term="proxy status" link="/dns/proxy-status/">proxied records</GlossaryTooltip> use the setting.',
        '<GlossaryTooltip term="TTL">cache lifetime</GlossaryTooltip>',
        "![Network tab with `curl` and [retry] details](~/assets/images/dns/example.png)",
        '<Stream id="video-123" title="Inspect the response" thumbnail="~/assets/preview.png" />',
        '<DirectoryListing product="ssl" descriptions />',
        '<Render product="dns" file="sample" /><br />',
    )

    mapped, issues = normalize_lines(lines, _SOURCE)

    assert [line.text for line in mapped] == [
        "All [proxied records](https://developers.cloudflare.com/dns/proxy-status/) use the setting.",
        "cache lifetime",
        "Network tab with `curl` and [retry] details",
        "Inspect the response",
        "",
        '<Render product="dns" file="sample" />',
    ]
    assert [
        (item.kind, item.disposition, item.source.start_line) for item in issues
    ] == [
        ("image", "excluded", 3),
        ("Stream", "excluded", 4),
        ("DirectoryListing", "excluded", 5),
    ]
    assert "~/assets/images/dns/example.png" in issues[0].reason
    assert "video-123" in issues[1].reason


def test_html_table_retains_nested_cells_with_no_rewriting() -> None:
    lines = (
        SourceLine(number=21, text="<table>", kind="markdown"),
        SourceLine(
            number=22,
            text="\t<tr><th>Directive</th><td><code>max-age</code><br /></td></tr>",
            kind="code",
        ),
        SourceLine(number=23, text="</table>", kind="markdown"),
        SourceLine(number=24, text="Next paragraph.", kind="markdown"),
    )

    mapped, issues = normalize_lines(lines, _SOURCE)

    assert [line.text for line in mapped] == [line.text for line in lines]
    assert all(line.rule == "verbatim" for line in mapped)
    assert len(issues) == 1
    (issue,) = issues
    assert issue.kind == "html_table"
    assert issue.disposition == "retained"
    assert (issue.source.start_line, issue.source.end_line) == (21, 23)


def test_executable_markup_is_omitted_and_marked_for_review() -> None:
    lines = _markdown(
        '<script src="https://example.test/dependency.js">',
        "ReadPageState();",
        "</script>",
        "export const hidden = ReadPageState();",
        "Keep this troubleshooting statement.",
    )

    mapped, issues = normalize_lines(lines, _SOURCE)

    assert [line.text for line in mapped if line.text] == [
        "Keep this troubleshooting statement."
    ]
    assert [
        (item.kind, item.disposition, item.source.start_line, item.source.end_line)
        for item in issues
    ] == [
        ("script", "review_required", 1, 3),
        ("export", "review_required", 4, 4),
    ]


def test_nested_active_tags_cannot_escape_as_glossary_or_image_text() -> None:
    lines = _markdown(
        '<GlossaryTooltip term="DNS" link="/dns/">A <script>local()</script> definition.</GlossaryTooltip>',
        "![A literal <iframe> string](~/assets/images/dns/example.png)",
    )

    mapped, issues = normalize_lines(lines, _SOURCE)

    assert [line.text for line in mapped] == [
        "A  definition.",
        r"A literal \<iframe\> string",
    ]
    assert [(item.kind, item.disposition) for item in issues] == [
        ("GlossaryTooltip", "review_required"),
        ("script", "review_required"),
        ("image", "excluded"),
    ]
