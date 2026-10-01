"""
Tests for .md -> .html link rewriting (anchors, queries, nav files) and heading-id/anchor parity.
"""

import re

import pytest

from docs_server import config
from docs_server.helpers import (
    convert_md_links_to_html,
    extract_table_of_contents,
    md_href_to_html,
    parse_sidebar_navigation,
    parse_topbar_links,
)
from docs_server.llms_service import transform_relative_to_absolute
from docs_server.markdown_service import render_markdown_to_html

# --------------------------------------------------------------------------- md_href_to_html


@pytest.mark.parametrize(
    ("link", "expected"),
    [
        ("page.md", "page.html"),
        ("page.md#sec", "page.html#sec"),
        ("page.md?a=b", "page.html?a=b"),
        ("dir/page.md?a=b#sec", "dir/page.html?a=b#sec"),
        ("../up/page.md#sec", "../up/page.html#sec"),
        ("/abs/page.md#sec", "/abs/page.html#sec"),
        ("my.md.notes.md", "my.md.notes.html"),
        ("my.md.notes.md#a.md", "my.md.notes.html#a.md"),
        ("page.md#", "page.html#"),
        ("page.md?", "page.html?"),
        ("page.md#a:b", "page.html#a:b"),
        # Unchanged
        ("#sec", "#sec"),
        ("?a=b", "?a=b"),
        ("page.html#sec", "page.html#sec"),
        ("page", "page"),
        ("notes.mdx", "notes.mdx"),
        ("dir.md/page", "dir.md/page"),
        ("page#x.md", "page#x.md"),
        ("https://example.com/foo.md#x", "https://example.com/foo.md#x"),
        ("http://example.com/foo.md", "http://example.com/foo.md"),
        ("//cdn.example.com/foo.md", "//cdn.example.com/foo.md"),
        ("mailto:me@example.com", "mailto:me@example.com"),
        (".md", ".md"),
        ("", ""),
    ],
)
def test_md_href_to_html(link: str, expected: str) -> None:
    assert md_href_to_html(link) == expected


# --------------------------------------------------------------------------- convert_md_links_to_html


@pytest.mark.parametrize(
    ("source", "expected"),
    [
        ("[x](page.md)", "[x](page.html)"),
        ("[x](page.md#sec)", "[x](page.html#sec)"),
        ("[x](dir/page.md?a=b#sec)", "[x](dir/page.html?a=b#sec)"),
        ("[x](my.md.notes.md)", "[x](my.md.notes.html)"),
        ("[a](a.md#1) and [b](b.md#2)", "[a](a.html#1) and [b](b.html#2)"),
        ("[x](https://example.com/foo.md#x)", "[x](https://example.com/foo.md#x)"),
        ("[x](https://example.com)", "[x](https://example.com)"),
        ("[x](#sec)", "[x](#sec)"),
        ("[x](page.html#sec)", "[x](page.html#sec)"),
        # Reference-style definitions
        ("[ref]: page.md#sec", "[ref]: page.html#sec"),
        ('  [ref]: <dir/page.md?a=b#sec> "T"', '  [ref]: <dir/page.html?a=b#sec> "T"'),
        ("[ref]: https://example.com/p.md#x", "[ref]: https://example.com/p.md#x"),
        ("[^1]: page.md", "[^1]: page.md"),  # footnote, not a link target
        # Inline HTML
        ('<a href="page.md#sec">x</a>', '<a href="page.html#sec">x</a>'),
        ("<a href='dir/page.md'>x</a>", "<a href='dir/page.html'>x</a>"),
        ('<a href="https://example.com/p.md#x">x</a>', '<a href="https://example.com/p.md#x">x</a>'),
        ('<img src="page.md">', '<img src="page.md">'),
    ],
)
def test_convert_md_links_to_html_cases(source: str, expected: str) -> None:
    assert convert_md_links_to_html(source) == expected


def test_convert_md_links_to_html_realistic_sso_link() -> None:
    src = "[Zie 09.01 § Kiezen](09_01_entra_service_object_en_toegang.md#5-stap-3-kiezen-hoe-streng-je-toegang-regelt)"
    assert convert_md_links_to_html(src) == (
        "[Zie 09.01 § Kiezen](09_01_entra_service_object_en_toegang.html#5-stap-3-kiezen-hoe-streng-je-toegang-regelt)"
    )


async def test_render_markdown_rewrites_anchor_links_in_html(tmp_path) -> None:
    html = await render_markdown_to_html("[Zie](page.md#sec) en [Q](d/p.md?a=b#s)", tmp_path / "x.md")
    assert 'href="page.html#sec"' in html
    assert 'href="d/p.html?a=b#s"' in html
    assert ".md" not in html


# --------------------------------------------------------------------------- sidebar / topbar


def test_parse_sidebar_navigation_preserves_anchor_and_only_replaces_extension(tmp_path, monkeypatch) -> None:
    (tmp_path / "sidebar.md").write_text(
        "# Nav\n"
        "* [Top](guide.md#intro)\n"
        "  * [Child](dir/page.md?a=b#sec)\n"
        "  * [Dots](my.md.notes.md)\n"
        "  * [Ext](https://example.com/x.md#y)\n"
    )
    monkeypatch.setattr(config.settings, "DOCS_ROOT", tmp_path)

    nav = parse_sidebar_navigation()

    assert nav[0]["link"] == "/guide.html#intro"
    assert [c["link"] for c in nav[0]["children"]] == [
        "/dir/page.html?a=b#sec",
        "/my.md.notes.html",
        "https://example.com/x.md#y",
    ]


def test_parse_topbar_links_preserves_anchor_in_links_and_logo(tmp_path, monkeypatch) -> None:
    (tmp_path / "topbar.md").write_text(
        "# Topbar\n"
        "## left\n"
        "* {{logo}} | [Home](index.md#top)\n"
        "## right\n"
        "* [Docs](docs/page.md?a=b#sec)\n"
        "* [Dots](my.md.notes.md)\n"
        "* [Ext](https://example.com/x.md#y)\n"
        "* [Anchor](#here)\n"
    )
    monkeypatch.setattr(config.settings, "DOCS_ROOT", tmp_path)

    topbar = parse_topbar_links()

    assert topbar["left"][0] == {"type": "logo_link", "title": "Home", "link": "/index.html#top"}
    assert [i["link"] for i in topbar["right"]] == [
        "/docs/page.html?a=b#sec",
        "/my.md.notes.html",
        "https://example.com/x.md#y",
        "#here",
    ]


# --------------------------------------------------------------------------- llms / raw mode unchanged


def test_llms_transform_keeps_md_anchor_links() -> None:
    base = "https://docs.example.com"
    assert transform_relative_to_absolute("[T](file.md#section)", base) == f"[T]({base}/file.md#section)"
    assert transform_relative_to_absolute("[T](dir/file.md)", base) == f"[T]({base}/dir/file.md)"
    assert ".html" not in transform_relative_to_absolute("[T](a.md#x) [U](b.md)", base)


async def test_llms_txt_fallback_keeps_md_anchor_links(tmp_path, monkeypatch) -> None:
    from docs_server.llms_service import generate_llms_txt_content

    (tmp_path / "index.md").write_text("# Home\n")
    (tmp_path / "sidebar.md").write_text("# Nav\n* [Guide](guide.md#intro)\n")
    monkeypatch.setattr(config.settings, "DOCS_ROOT", tmp_path)

    content = await generate_llms_txt_content("https://docs.example.com")

    assert "guide.md#intro" in content
    assert "guide.html" not in content


# --------------------------------------------------------------------------- heading ids vs anchors


def _render(source: str) -> str:
    """Render markdown with the server's toc configuration."""
    import markdown

    md = markdown.Markdown(
        extensions=config.settings.markdown_extensions, extension_configs=config.settings.markdown_extension_configs
    )
    return md.convert(source)


def _heading_ids(markdown_source: str) -> dict[str, str]:
    """Render markdown and return {heading text: id}."""
    return {item["title"]: item["id"] for item in extract_table_of_contents(_render(markdown_source))}


@pytest.mark.parametrize(
    ("heading", "anchor"),
    [
        ("1. De drie app-rollen", "1-de-drie-app-rollen"),
        ("Verkort stappenplan (TL;DR)", "verkort-stappenplan-tldr"),
        ("5. Stap 3 — Kiezen hoe streng je toegang regelt", "5-stap-3-kiezen-hoe-streng-je-toegang-regelt"),
        ("UC-2-002 Manage Template Versions", "uc-2-002-manage-template-versions"),
        ("Café & Crème", "cafe-creme"),  # accents stripped (ASCII-only slugs)
        ("Heading met `code` en *nadruk*", "heading-met-code-en-nadruk"),
    ],
)
def test_heading_id_matches_documented_anchor(heading: str, anchor: str) -> None:
    ids = _heading_ids(f"## {heading}\n")
    assert list(ids.values()) == [anchor]


def test_heading_ids_duplicates_use_underscore_suffix() -> None:
    html_ids = re.findall(r'id="([^"]+)"', _render("## Dup\n\n## Dup\n\n## Dup\n"))
    assert html_ids == ["dup", "dup_1", "dup_2"]  # NOT GitHub-style "dup-1"
