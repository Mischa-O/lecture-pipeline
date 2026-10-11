"""Rendering a transcript into the HTML viewer. The page builds its DOM from inlined JSON,
so these check the page shell and that JSON: the cues, their seconds, the headings, the
relative video name, and that untrusted text cannot break out of the data block or inject
markup."""

import json
import re
import shutil
import subprocess
import urllib.parse

import pytest

from video_to_transcript.transcript import Heading, Segment, VttDocument
from video_to_transcript.viewer import (
    CollectionEntry,
    _relative_url,
    render_collection_page,
    render_video_page,
)


def data_of(page: str) -> dict:
    """The inlined transcript JSON, with the `<` escaping undone, as the page's script reads it."""
    marker = '<script type="application/json" id="data">'
    start = page.index(marker) + len(marker)
    end = page.index("</script>", start)
    payload = page[start:end]
    assert "<" not in payload, "the data block must contain no raw '<' (a </script> would end it)"
    return json.loads(payload.replace("\\u003c", "<"))


def a_document() -> VttDocument:
    return VttDocument(
        cues=(Segment(1.5, 3.0, "First line."), Segment(12.0, 14.0, "Second thought.")),
        headings=(Heading(12.0, "Part two"),),
        title="My Talk",
    )


def test_video_page_is_a_self_contained_html_document():
    page = render_video_page(a_document(), "clip.mp4", "My Talk")
    assert page.startswith("<!doctype html>")
    assert "<title>My Talk</title>" in page
    assert page.count("</html>") == 1
    # Self-contained: the style and script are inline, and nothing is fetched at runtime.
    assert "<style>" in page and "<script>" in page
    assert_nothing_fetched(page)


def test_video_page_carries_every_cue_with_its_seconds_and_text():
    data = data_of(render_video_page(a_document(), "clip.mp4", "My Talk"))
    assert data["kind"] == "video"
    assert data["video"] == "./clip.mp4"  # a scheme-less relative URL
    assert [(c["s"], c["t"]) for c in data["cues"]] == [(1.5, "First line."), (12.0, "Second thought.")]
    # Click-to-seek needs the start seconds; play-follow and paragraph gaps need the end.
    assert data["cues"][0]["e"] == 3.0


def test_video_page_attaches_a_heading_to_the_cue_that_starts_its_section():
    data = data_of(render_video_page(a_document(), "clip.mp4", "My Talk"))
    assert "h" not in data["cues"][0]
    assert data["cues"][1]["h"] == "Part two"


def test_video_page_escapes_untrusted_text_so_it_cannot_break_out_or_inject():
    # A cue whose text contains a </script> and an HTML tag must not end the data block or
    # add markup. data_of asserts no raw '<' survives; here we confirm the text is preserved
    # verbatim for the script to render through textContent.
    nasty = "</script><img src=x onerror=alert(1)> & done"
    document = VttDocument(cues=(Segment(0.0, 1.0, nasty),), headings=(), title=nasty)
    page = render_video_page(document, "clip.mp4", nasty)
    assert "<img src=x" not in page  # the tag never appears unescaped anywhere in the page
    data = data_of(page)
    assert data["cues"][0]["t"] == nasty  # the exact text is preserved for textContent rendering


def test_video_page_title_defaults_are_the_callers_business():
    # render_video_page uses exactly the title it is given; the CLI decides the fallback.
    data = data_of(render_video_page(a_document(), "a b.mp4", "Given"))
    assert data["title"] == "Given"
    assert data["video"] == "./a%20b.mp4"  # a space is percent-encoded in the relative URL


def test_video_page_neutralizes_a_scheme_in_a_filename():
    # A file named like a javascript:/data: URL must become a plain relative path, not a link
    # that runs script when clicked. The ':' is encoded and the './' prefix forbids a scheme.
    page = render_video_page(a_document(), "javascript:alert(1).mp4", "x")
    data = data_of(page)
    assert data["video"] == "./javascript%3Aalert%281%29.mp4"
    assert "javascript:" not in page


@pytest.mark.parametrize(
    "name",
    [
        "javascript:alert(1).mp4",
        "data:text/html,x.mp4",
        "a:b.mp4",
        "a#b.mp4",
        "a?b.mp4",
        "a%2.mp4",
        "nörd.mp4",
        "//evil/x.mp4",
        "a\\b.mp4",
        "sub/clip.mp4",
    ],
)
def test_relative_url_is_always_a_scheme_less_relative_reference(name):
    url = _relative_url(name)
    assert url.startswith("./")  # the prefix stops the first segment reading as a scheme
    parts = urllib.parse.urlsplit(url)
    assert parts.scheme == "" and parts.netloc == ""  # no scheme, no protocol-relative host


def test_page_never_uses_an_html_sink():
    # The escaping and _relative_url defenses rely on text reaching the DOM only as text.
    # A regression to an HTML sink would void them, so the page must contain none.
    page = render_video_page(a_document(), "clip.mp4", "t")
    page += render_collection_page([CollectionEntry("L1", "a.mp4", "a.html", a_document())], "C")
    for sink in ("innerHTML", "outerHTML", "document.write", "insertAdjacentHTML"):
        assert sink not in page


def test_generated_script_is_valid_javascript(tmp_path):
    # A cheap guard that the inlined script parses: an edit turning a Python escape (\\d) into
    # a real one would break the page silently. Skipped where node is not installed.
    node = shutil.which("node")
    if node is None:
        pytest.skip("node is not installed")
    page = render_video_page(a_document(), "clip.mp4", "t")
    script = re.search(r"<script>\n(.*?)\n</script>", page, re.DOTALL).group(1)
    source = tmp_path / "viewer.js"
    source.write_text(script, encoding="utf-8")
    result = subprocess.run([node, "--check", str(source)], capture_output=True, text=True, check=False)
    assert result.returncode == 0, result.stderr


def test_collection_page_lists_each_recording_with_relative_paths():
    entries = [
        CollectionEntry("Lecture 1", "lec1.mp4", "lec1.html", a_document()),
        CollectionEntry("Lecture 2", "sub/lec2.mp4", "sub/lec2.html", a_document()),
    ]
    data = data_of(render_collection_page(entries, "Course XY"))
    assert data["kind"] == "collection"
    assert data["title"] == "Course XY"
    assert [v["title"] for v in data["videos"]] == ["Lecture 1", "Lecture 2"]
    # Scheme-less relative URLs, forward slashes kept so a sub-path link works in a browser.
    assert [v["video"] for v in data["videos"]] == ["./lec1.mp4", "./sub/lec2.mp4"]
    assert [v["page"] for v in data["videos"]] == ["./lec1.html", "./sub/lec2.html"]
    # Each recording carries its cues' seconds and text so the overview can search them.
    assert data["videos"][0]["cues"][0] == {"s": 1.5, "t": "First line."}


def test_collection_page_keeps_each_recordings_own_cues():
    # Distinct transcripts per recording, so a cross-wiring (one video getting another's
    # cues) would be caught — the overview must search each recording's own text.
    one = VttDocument(cues=(Segment(0.0, 1.0, "alpha one"),), headings=(), title=None)
    two = VttDocument(cues=(Segment(2.5, 3.0, "beta two"),), headings=(), title=None)
    data = data_of(render_collection_page(
        [CollectionEntry("L1", "a.mp4", "a.html", one), CollectionEntry("L2", "b.mp4", "b.html", two)],
        "C",
    ))
    assert data["videos"][0]["cues"] == [{"s": 0.0, "t": "alpha one"}]
    assert data["videos"][1]["cues"] == [{"s": 2.5, "t": "beta two"}]


def test_collection_page_is_one_self_contained_document():
    page = render_collection_page([CollectionEntry("L1", "a.mp4", "a.html", a_document())], "C")
    assert page.startswith("<!doctype html>")
    assert_nothing_fetched(page)


def assert_nothing_fetched(page: str) -> None:
    """The page loads no external resource at runtime: no linked stylesheet, external script,
    `@import`, or `fetch`. A spec URL inside a comment is not a load, so it is allowed."""
    for mechanism in ("<link", "<script src", "@import", "url(http", "fetch("):
        assert mechanism not in page, f"page fetches via {mechanism!r}"
