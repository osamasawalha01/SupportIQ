import pytest

from supportiq.data.mdx_inventory import (
    MdxInventoryError,
    PartialReference,
    inspect_mdx,
)

SOURCE = "src/content/docs/dns/example.mdx"


def test_inventory_records_local_component_imports_and_literal_render_locations() -> (
    None
):
    content = b"""---
title: Synthetic DNS support article
---
import { Render as Include, Details } from "~/components";

<Details title="Example > description">
<Include
    params={{ label: "Advanced > settings", detail: { body: "<Render file='ignored' product='dns' />" } }}
    product='dns'
    file="troubleshooting-basics"
/>
</Details>
<Render file="retry-check" product="support" />"""

    result = inspect_mdx(content, SOURCE)

    assert result.components == ("Details", "Include", "Render")
    assert result.partials == (
        PartialReference("src/content/partials/dns/troubleshooting-basics.mdx", 7),
        PartialReference("src/content/partials/support/retry-check.mdx", 13),
    )
    assert "line 4: import Include" in result.review_notes
    assert "line 6: component Details" in result.review_notes
    assert "line 7: Render params requires review" in result.review_notes


def test_examples_and_comments_do_not_create_dependencies() -> None:
    content = b"""See `<Render file={example} />` before reading the example.

- ````mdx
  import { NeverUsed } from "~/components";
  ```
  <Render file={fake} />
  ````

> ~~~mdx
> <Render file="fake" product="example" />
> ~~~

<!-- <Render file={commentedOut} /> -->
{/* <Render file={alsoCommentedOut} /> */}
<Render file="actual" product="dns" />""".replace(b"\n", b"\r\n")

    result = inspect_mdx(content, SOURCE)

    assert result.components == ("Render",)
    assert result.partials == (
        PartialReference("src/content/partials/dns/actual.mdx", 15),
    )
    assert result.review_notes == ("line 15: component Render",)


def test_fence_inside_a_comment_does_not_hide_later_dependencies() -> None:
    content = b"""<!--
```mdx
<Render file={example} />
-->
<Render file="actual" product="dns" />"""

    result = inspect_mdx(content, SOURCE)

    assert result.partials == (
        PartialReference("src/content/partials/dns/actual.mdx", 5),
    )


def test_inventory_resolves_namespace_and_direct_component_aliases() -> None:
    content = b"""import * as library from "~/components";
import Include from "~/components/Render.astro";
<library.Render product="dns" file="first" />
<Include product="dns" file="second" />"""

    result = inspect_mdx(content, SOURCE)

    assert result.components == ("Include", "library", "library.Render")
    assert result.partials == (
        PartialReference("src/content/partials/dns/first.mdx", 3),
        PartialReference("src/content/partials/dns/second.mdx", 4),
    )


def test_inventory_flags_references_and_dynamic_content_for_review() -> None:
    content = """---
params:
  - hostname
---
import screenshot from "~/assets/images/dns/help.png";
<!-- SPDX-License-Identifier: CC-BY-4.0 -->
![Example](https://assets.example.test/image.png)
[Cloudflare DNS](/dns/)
[Cloudflare Docs](https://developers.cloudflare.com/dns/)
[Other reference](https://vendor.example.test/article)
<Details title={props.hostname}>Troubleshooting notes</Details>
Use this URL for {props.hostname} and check the response.
هذا مثال.
""".encode()

    result = inspect_mdx(content, SOURCE)

    assert result.components == ("Details", "screenshot")
    assert result.partials == ()
    assert result.review_notes == (
        "line 2: partial params require review",
        "line 5: import screenshot",
        "line 5: imported asset reference",
        "line 6: license notice candidate",
        "line 7: external asset reference",
        "line 7: image or media reference",
        "line 10: external link",
        "line 11: component Details",
        "line 11: dynamic MDX expression requires review",
        "line 12: dynamic MDX expression requires review",
    )


def test_external_imports_and_assets_are_review_items() -> None:
    content = b"""import * as vendor from "https://vendor.example.test/components.js";
import screenshot from "https://assets.example.test/screenshot.png";
<vendor.Render product="dns" file="untrusted" />
<img src="https://assets.example.test/inline.jpg" alt="Example" />"""

    result = inspect_mdx(content, SOURCE)

    assert result.partials == ()
    assert result.review_notes == (
        "line 1: external import reference",
        "line 1: import vendor",
        "line 2: external asset reference",
        "line 2: import screenshot",
        "line 2: imported asset reference",
        "line 3: component vendor.Render",
        "line 4: external asset reference",
        "line 4: image or media reference",
    )


def test_explicit_spdx_header_in_fenced_example_requires_review() -> None:
    content = b"""```js
// SPDX-License-Identifier: GPL-3.0-only
const config = { license: "example value" };
```"""

    result = inspect_mdx(content, SOURCE)

    assert result.review_notes == ("line 2: license notice candidate",)


@pytest.mark.parametrize(
    ("tag", "reason"),
    [
        (b'<Render file={choose()} product="dns" />', "requires safe literal"),
        (b'<Render file="example" product={kind} />', "requires safe literal"),
        (b'<Render file="../outside" product="dns" />', "requires safe literal"),
        (b'<Render file="nested/../outside" product="dns" />', "requires safe literal"),
        (b'<Render file="nested//file" product="dns" />', "requires safe literal"),
        (b'<Render file="/nested/file" product="dns" />', "requires safe literal"),
        (rb'<Render file="nested\file" product="dns" />', "requires safe literal"),
        (b'<Render file="example" product="../ssl" />', "requires safe literal"),
        (b'<Render file="example.mdx" product="dns" />', "requires safe literal"),
        (b'<Render file="%2e%2e%2foutside" product="dns" />', "requires safe literal"),
        (
            b'<Render product="dns" params={{ file: "fake" }} />',
            "requires safe literal",
        ),
        (
            b'<Render file="example" product="dns" {...props} />',
            "spread Render properties",
        ),
        (b'<Render file="example"file="other" product="dns" />', "malformed"),
        (
            b'<Render file="example" file="other" product="dns" />',
            "duplicate Render file",
        ),
        (b'<Render file="example" product="dns"', "unclosed Render tag"),
        (b"<Render", "unclosed Render tag"),
        (b'<Render file=example product="dns" />', "malformed Render file property"),
        (b'<Render file="example"} product="dns" />', "unclosed Render tag"),
    ],
)
def test_unresolved_render_ref_fails_with_source_location(
    tag: bytes, reason: str
) -> None:
    with pytest.raises(MdxInventoryError, match=rf"{SOURCE}:2: .*{reason}"):
        inspect_mdx(b"Synthetic fixture.\n" + tag, SOURCE)


def test_inventory_fails_closed_for_invalid_utf8() -> None:
    with pytest.raises(MdxInventoryError, match=rf"{SOURCE}: invalid UTF-8"):
        inspect_mdx(b"Text \xff", SOURCE)


def test_nested_literal_and_legacy_partial_parameters_have_source_locations() -> None:
    text = b'---\ninputParameters: logsURL\n---\n<Render file="tunnel/tunnel-status" product="cloudflare-one" />\n'
    result = inspect_mdx(text, SOURCE)
    assert result.partials == (
        PartialReference(
            "src/content/partials/cloudflare-one/tunnel/tunnel-status.mdx", 4
        ),
    )
    assert "line 2: partial params require review" in result.review_notes


def test_known_render_slug_alias_is_revision_bound() -> None:
    text = b'<Render file="tls-13-cipher-limitations" product="ssl" />'
    resolved = inspect_mdx(
        text, SOURCE, upstream_commit="be75601da344ef0b015d0c3b6d31b97b26f684cd"
    )
    other = inspect_mdx(text, SOURCE, upstream_commit="a" * 40)
    assert resolved.partials == (
        PartialReference("src/content/partials/ssl/tls-1.3-cipher-limitations.mdx", 1),
    )
    assert "line 1: pinned Render slug alias" in resolved.review_notes
    assert other.partials == (
        PartialReference("src/content/partials/ssl/tls-13-cipher-limitations.mdx", 1),
    )
