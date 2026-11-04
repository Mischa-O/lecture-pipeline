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


def script_of(page: str) -> str:
    """The inlined behavior script (not the JSON data block, which is a typed <script>)."""
    return re.search(r"<script>\n(.*?)\n</script>", page, re.DOTALL).group(1)


def test_recording_page_wires_its_controls():
    # These controls are behavior the browser runs, so the guard is that each one's wiring is
    # present in the inlined script and style. The asserts pin not just that a control exists
    # but the clauses a silent regression would drop (the typing guard, the rate bound, the
    # zoom's preventDefault, the splitter clamp), each on its own line so a failure names the
    # one control at fault. test_generated_script_is_valid_javascript proves the script parses.
    page = render_video_page(a_document(), "clip.mp4", "My Talk")
    script = script_of(page)
    style = re.search(r"<style>\n(.*?)\n</style>", page, re.DOTALL).group(1)

    # Fullscreen on `f`, with the iOS video-only fallback.
    assert 'e.key === "f"' in script, "f-key fullscreen"
    assert "requestFullscreen" in script and "webkitEnterFullscreen" in script, "fullscreen request + iOS fallback"

    # Playback speed: the five rates, a click that sets the rate, digit-key selection bounded
    # to the rate count (so keys past the list stay no-ops) and mapping each key to its own
    # rate, and the defaultPlaybackRate assignment (not just the word) that keeps the chosen
    # rate across the collection page's src swap.
    assert "RATES = [1, 1.25, 1.5, 1.75, 2]" in script, "the five speed rates"
    assert "videoEl.defaultPlaybackRate = r" in script, "rate kept across a src swap"
    assert 'closest("button.speed")' in script and "setRate(parseFloat(b.dataset.r))" in script, "a click sets that rate"
    assert ".ctl " in style and ".ctl.speed.active" in style, "control buttons styled"
    assert "d <= RATES.length" in script, "digit keys bounded to the rate count"
    assert "setRate(RATES[d - 1])" in script, "each digit maps to its own rate"

    # Space toggles play/pause (and suppresses the page-scroll default); Left/Right seek, with
    # each arrow tied to its own direction so a sign flip is caught. All global.
    assert re.search(r'e\.key === " "\) \{ e\.preventDefault\(\); playPause', script), "space toggles and stops page scroll"
    assert "videoEl.paused" in script, "play/pause branches on paused state"
    assert re.search(r'ArrowLeft".*?currentTime - SEEK_STEP', script), "Left seeks back"
    assert re.search(r'ArrowRight".*?currentTime \+ SEEK_STEP', script), "Right seeks forward"

    # Picture-in-picture: a button left of the speeds (controlEls before the rates) and the m/p
    # keys, standard API plus the Safari presentation-mode fallback, shown only where a
    # scriptable PiP exists (the pipOk guard, not an always-on dead button in Firefox).
    assert 'class: "ctl pip"' in script and "pipBtn.appendChild(pipIcon())" in script, "picture-in-picture icon button"
    assert '"aria-label": "Picture-in-picture"' in script, "the icon button keeps an accessible label"
    assert 'svg("svg"' in script and "createElementNS" in script, "the glyph is built as SVG through the DOM, not an HTML string"
    assert "controlEls.concat(speedBtns)" in script, "PiP sits left of the speed buttons"
    assert 'e.key === "m"' in script and 'e.key === "p"' in script, "m/p open picture-in-picture"
    assert "requestPictureInPicture" in script and "webkitSetPresentationMode" in script, "PiP standard API + Safari fallback"
    assert "if (pipOk)" in script and "pictureInPictureEnabled" in script and "webkitSupportsPresentationMode" in script, "shown only where PiP exists"
    assert re.search(r'if \(pipOk && \(e\.key === "m"', script), "the m/p keys share the pipOk guard (no dead key where PiP is absent)"

    # The keyboard shortcuts yield to a focused text field (pinning the `return`, the effect,
    # not just the condition) and to a modifier combo, so neither a typed query nor a browser
    # shortcut like ctrl+F is caught.
    assert 'a.tagName === "INPUT"' in script, "typing guard tests the focused field"
    assert '=== "TEXTAREA")) return' in script, "typing guard returns before acting"
    assert re.search(r"if \(e\.metaKey \|\| e\.ctrlKey \|\| e\.altKey\) return;", script), "shortcuts yield to a modifier combo"

    # Ctrl/pinch + wheel zooms the transcript text, not the video, and now from anywhere on the
    # page (the listener is on the document). It must return on a plain wheel and then
    # preventDefault, which is what suppresses the browser's own page zoom.
    assert "--tscale" in script and "--tscale" in style, "ctrl-wheel text zoom"
    assert 'document.addEventListener("wheel"' in script, "zoom works anywhere, not only over the transcript"
    assert re.search(r"!e\.ctrlKey\)\s*return;\s*e\.preventDefault\(\)", script), "zoom suppresses native page zoom"
    assert "passive: false" in script, "zoom wheel listener is non-passive"
    assert "scale + (e.deltaY < 0 ? 0.1 : -0.1)" in script and "Math.min(3, Math.max(0.6" in script, "zoom steps and clamps"

    # A draggable divider resizes the panes (and so the video), clamped against the pane
    # minimums so a drag cannot collapse either side, re-clamped when the window shrinks, and
    # hidden on the narrow stacked layout. clampLeft's arithmetic is pinned behaviorally in
    # test_splitter_clamp_keeps_both_panes_open.
    assert "col-resize" in style and "gridTemplateColumns" in script, "draggable splitter"
    assert "clampLeft" in script and "RIGHT_MIN" in script, "splitter clamp keeps the panes open"
    assert 'addEventListener("resize"' in script, "a shrunk window re-clamps the split"
    assert re.search(r"@media[^{]*\{[^@]*\.splitter\s*\{\s*display:\s*none", style, re.DOTALL), "splitter hidden on narrow layout"

    # Async play-follow: timeupdate scrolls only while following; a manual wheel/touch decouples
    # and any of the three synced jump buttons (or a line click) re-couples. The playing line is
    # centered, not merely scrolled into the nearest edge.
    assert "setActive(indexAt(videoEl.currentTime), following)" in script, "timeupdate scroll is gated by follow state"
    assert re.search(r'"touchmove".*?if \(following\) follow\(false\)', script), "a manual touch decouples"
    assert "following = on; jumps.forEach" in script, "all jump buttons share the follow state"
    assert "var jumps = [jumpTop, jumpPlayer, jumpBottom]" in script, "the three buttons are in one array"
    assert re.search(r'jumps\.forEach\(function \(b\) \{\s*b\.addEventListener\("click"', script), "every jump button re-couples on click"
    assert "player.controls.appendChild(jumpPlayer)" in script, "the player-row jump button is mounted"
    assert script.count('text: "Jump to playing"') == 3 and ".jump-bottom" in style, "three synced jump buttons, one at the foot"
    assert re.search(r'function scrollToActive\(\)[^}]*block: "center"', script, re.DOTALL), "the play-follow scroll centers the playing line"

    # The recording player has no status/time line (removed): a `.now` is built exactly once in
    # the whole script, and it belongs to the overview page, which updates it on a recording
    # pick and (with the time) on a search hit.
    assert script.count('class: "now"') == 1, "only the overview keeps a status line"
    assert script.count("now.textContent = v.title") == 2, "the overview updates its line on a pick and a search hit"


def test_cmd_or_ctrl_k_focuses_the_search_box():
    # The one modifier shortcut, handled before the modifier-yield guard (the deliberate
    # exception), focusing and selecting the search box so a query replaces the old one.
    script = script_of(render_video_page(a_document(), "clip.mp4", "t"))
    assert '(e.metaKey || e.ctrlKey) && !e.altKey && (e.key === "k"' in script, "Cmd/Ctrl+K is the modifier exception"
    assert 'document.getElementById("search")' in script and "box.focus(); box.select()" in script, "it focuses and selects the box"
    # It sits above the modifier-yield, so the yield does not eat it.
    assert script.index("(e.metaKey || e.ctrlKey) && !e.altKey") < script.index("if (e.metaKey || e.ctrlKey || e.altKey) return;")


def test_shortcuts_help_button_and_popover():
    page = render_video_page(a_document(), "clip.mp4", "t")
    script = script_of(page)
    style = re.search(r"<style>\n(.*?)\n</style>", page, re.DOTALL).group(1)
    assert 'class: "help"' in script and 'text: "?"' in script, "a ? button in the toolbar"
    assert "help-panel" in script and ".help-panel" in style, "a popover, styled"
    assert 'e.key === "?"' in script, "the ? key also toggles the popover"
    assert 'if (pipOk) SHORTCUTS.push(["M / P"' in script, "the picture-in-picture row shows only where pipOk holds"
    assert 'if (e.key === "Escape") { setHelp(false)' in script, "Escape closes the popover"
    assert "function blurOnEscape" in script and "blurOnEscape(search)" in script, "Escape blurs a focused search box"


def test_both_pages_build_their_player_through_the_shared_helper():
    # Fullscreen and speed belong to both pages. One script serves both, so the helper is
    # defined once and each page builder mounts its player through it, not reimplemented per
    # page. The collection page carries the same script, so the per-recording page proves both.
    # Keyed on the exact mount statement (not a bare "buildPlayer(" count, which a comment
    # mentioning the helper would inflate): one definition, one mount per builder.
    video = script_of(render_video_page(a_document(), "clip.mp4", "t"))
    collection = script_of(render_collection_page([CollectionEntry("L1", "a.mp4", "a.html", a_document())], "C"))
    assert video == collection, "one script serves both pages"
    assert video.count("function buildPlayer(") == 1, "the player helper is defined once"
    assert video.count("var player = buildPlayer(") == 2, "each page builder mounts through the helper"
    assert video.count("function mountPanes(") == 1, "the pane-mount tail is defined once"
    assert video.count("mountPanes(left, right);") == 2, "each page builder mounts through the shared tail"


def test_splitter_clamp_keeps_both_panes_open(tmp_path):
    # The splitter clamp is the one pure function in the page, so its arithmetic is checked for
    # real: extract its constants and body from the inlined script and run them in node, the
    # way test_generated_script_is_valid_javascript shells to node. A string-presence assert
    # cannot tell a correct clamp from an inverted one; this can. Skipped where node is absent.
    node = shutil.which("node")
    if node is None:
        pytest.skip("node is not installed")
    script = script_of(render_video_page(a_document(), "clip.mp4", "t"))
    consts = re.search(r"var LEFT_MIN =[^;]*;", script).group(0)
    clamp = re.search(r"function clampLeft\(x, width\) \{.*?\n  \}", script, re.DOTALL).group(0)
    # left=320/right=400/gap=8: at width 1200 the left pane clamps into [320, 1200-400-8=792],
    # and at 700 the two minimums plus the gap do not fit, so the clamp refuses with null.
    probe = "console.log(JSON.stringify([clampLeft(100,1200),clampLeft(900,1200),clampLeft(500,1200),clampLeft(600,700)]));"
    source = tmp_path / "clamp.js"
    source.write_text(consts + "\n" + clamp + "\n" + probe, encoding="utf-8")
    result = subprocess.run([node, str(source)], capture_output=True, text=True, check=False)
    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout) == [320, 792, 500, None]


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


def test_video_page_marks_a_subheading_with_its_level():
    # A level-2 heading cue carries only `h`; a level-3 sub-heading cue also carries `hl: 3`.
    document = VttDocument(
        cues=(Segment(0.0, 1.0, "a"), Segment(5.0, 6.0, "b")),
        headings=(Heading(0.0, "Section", 2), Heading(5.0, "Sub-topic", 3)),
        title=None,
    )
    data = data_of(render_video_page(document, "clip.mp4", "t"))
    assert data["cues"][0]["h"] == "Section" and "hl" not in data["cues"][0]
    assert data["cues"][1]["h"] == "Sub-topic" and data["cues"][1]["hl"] == 3


def test_full_text_renders_a_subheading_as_a_smaller_nested_h3():
    page = render_video_page(a_document(), "clip.mp4", "t")
    script = script_of(page)
    style = re.search(r"<style>\n(.*?)\n</style>", page, re.DOTALL).group(1)
    assert "c.hl === 3" in script and 'class: "heading subheading"' in script, "a sub-heading renders as a nested h3"
    assert ".heading.subheading" in style, "the sub-heading is styled smaller"


def test_both_views_render_headings_through_the_level_aware_helper():
    # Both the line-by-line and the full-text builders must emit headings through headingEl,
    # so a sub-heading keeps its level in both views and neither hardcodes an <h2>; and the
    # helper must keep the two-way split (level 3 -> nested h3, else the section h2).
    script = script_of(render_video_page(a_document(), "clip.mp4", "t"))
    assert script.count("appendChild(headingEl(c))") == 2, "both views use the level-aware helper"
    assert "c.hl === 3" in script
    assert 'el("h3", { class: "heading subheading"' in script
    assert 'el("h2", { class: "heading"' in script


def test_video_page_marks_paragraph_start_cues():
    # A cue whose start is in paragraph_starts carries `p: true`; the others do not. The
    # full-text view opens a new paragraph on it (checked in the script test below).
    document = VttDocument(
        cues=(Segment(0.0, 1.0, "a"), Segment(1.2, 2.0, "b"), Segment(2.1, 3.0, "c")),
        headings=(),
        title=None,
        paragraph_starts=(2.1,),
    )
    data = data_of(render_video_page(document, "clip.mp4", "t"))
    assert "p" not in data["cues"][0] and "p" not in data["cues"][1]
    assert data["cues"][2]["p"] is True


def test_full_text_opens_a_paragraph_on_a_marked_cue():
    # The full-text builder starts a new paragraph on a NOTE-para cue (`c.p`), alongside the
    # existing heading and silence-gap triggers.
    script = script_of(render_video_page(a_document(), "clip.mp4", "t"))
    assert "i === 0 || c.h || c.p || (c.s - cues[i - 1].e > GAP)" in script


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
