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

from lecture_pipeline.transcript import Heading, Segment, VttDocument
from lecture_pipeline.viewer import (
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
    assert "var t = videoEl.currentTime;" in script and "setActive(indexAt(t), following)" in script, "timeupdate scroll is gated by follow state"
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


def _matcher_source(script: str) -> str:
    """The search matcher's pure functions, lifted from the inlined script so they can be run in
    node — the same technique as test_splitter_clamp_keeps_both_panes_open, because a
    string-presence assert cannot tell an accent fold or a typo cap from a broken one."""
    parts = [re.search(r"var WORD_RE = [^;]*;", script).group(0)]
    for fn in ("fold", "tokenize", "queryTerms", "termTol", "editWithin", "termMatchesWord", "searchRanges"):
        parts.append(re.search(r"function " + fn + r"\(.*?\n  \}", script, re.DOTALL).group(0))
    return "\n".join(parts)


def test_search_matcher_folds_accents_tolerates_typos_and_highlights_whole_words(tmp_path):
    # The matcher is pure logic, so it is checked for real in node: it must fold accents and
    # punctuation, tolerate a bounded typo, keep short queries exact (no fuzz into noise), find
    # every term of a multi-word query in any order, and return whole-word ranges that map back
    # to the original text. Skipped where node is absent.
    node = shutil.which("node")
    if node is None:
        pytest.skip("node is not installed")
    script = script_of(render_video_page(a_document(), "clip.mp4", "t"))
    probe = r"""
      function hl(text, q) { var r = searchRanges(tokenize(text), queryTerms(q));
        return r && r.map(function (x) { return text.slice(x[0], x[1]); }); }
      console.log(JSON.stringify({
        exact: hl("Neural networks learn", "neural"),
        accentInQuery: hl("Uber alles", "\u00fcber"),
        accentInText: hl("\u00dcber alles", "uber"),
        contraction: hl("I don\u2019t know", "dont"),
        typoTransposition: hl("the neural net", "nueral"),
        shortStaysExact: searchRanges(tokenize("the car"), queryTerms("cat")),
        multiTermAnyOrder: hl("machine learning models", "models machine"),
        noMatch: searchRanges(tokenize("hello world"), queryTerms("zebra")),
        prefixWhileTyping: hl("transformer block", "transf"),
        longQueryDoesNotOvermatchShortWord: searchRanges(tokenize("the works here"), queryTerms("networks")),
        // The tolerance cap grows with term length (termTol: 0 / 1 / 2 for <=3 / <=6 / >=7). Pin
        // each bucket so an over-tolerant or off-by-one cap is caught, not just the <=3 boundary.
        tol4OneEdit: hl("the cart here", "care"),
        tol4TwoEdits: searchRanges(tokenize("the cope here"), queryTerms("care")),
        tol6OneEdit: hl("the modles here", "models"),
        tol6TwoEdits: searchRanges(tokenize("the module here"), queryTerms("models")),
        // The widest bucket: a term of 7+ characters tolerates two edits but not three.
        tol9TwoEdits: hl("the algoxithx here", "algorithm"),
        tol9ThreeEdits: searchRanges(tokenize("the algoxixhx here"), queryTerms("algorithm")),
        // A term matches a word as a substring anywhere, not only as a prefix.
        substringMiddle: hl("the internet here", "net")
      }));
    """
    source = tmp_path / "matcher.js"
    source.write_text(_matcher_source(script) + "\n" + probe, encoding="utf-8")
    result = subprocess.run([node, str(source)], capture_output=True, text=True, check=False)
    assert result.returncode == 0, result.stderr
    out = json.loads(result.stdout)
    assert out["exact"] == ["Neural"], "a plain query highlights the matched word"
    assert out["accentInQuery"] == ["Uber"] and out["accentInText"] == ["\u00dcber"], "accents fold both ways"
    assert out["contraction"] == ["don\u2019t"], "an apostrophe stays inside the word, so 'dont' highlights 'don’t' whole"
    assert out["typoTransposition"] == ["neural"], "a transposed pair of letters still matches"
    assert out["shortStaysExact"] is None, "a 3-letter query does not fuzz (cat !~ car)"
    assert out["multiTermAnyOrder"] == ["machine", "models"], "every term matches, in any order"
    assert out["noMatch"] is None, "a word that is nowhere returns no match"
    assert out["prefixWhileTyping"] == ["transformer"], "a prefix typed so far matches its word"
    assert out["longQueryDoesNotOvermatchShortWord"] is None, "'networks' must not match the unrelated word 'works'"
    assert out["tol4OneEdit"] == ["cart"], "a 4-char term tolerates one edit"
    assert out["tol4TwoEdits"] is None, "a 4-char term does not tolerate two edits (care !~ cope)"
    assert out["tol6OneEdit"] == ["modles"], "a 6-char term tolerates one edit"
    assert out["tol6TwoEdits"] is None, "a 6-char term does not fuzz into noise (models !~ module)"
    assert out["tol9TwoEdits"] == ["algoxithx"], "a 7+-char term tolerates two edits"
    assert out["tol9ThreeEdits"] is None, "a 7+-char term does not tolerate three edits"
    assert out["substringMiddle"] == ["internet"], "a term matches as a substring anywhere, not only a prefix"


def test_cursor_step_and_resume_policy_are_correct(tmp_path):
    # Two pure helpers decide the trickiest resume/cursor logic (the cursor wrap, and whether a
    # position is worth remembering — the latter already had to be fixed once). Run them in node
    # so a semantically-broken refactor fails, not just a renamed string. Skipped where node absent.
    node = shutil.which("node")
    if node is None:
        pytest.skip("node is not installed")
    script = script_of(render_video_page(a_document(), "clip.mp4", "t"))
    parts = [re.search(r"var MIN_RESUME_S = [^;]*;", script).group(0)]
    for fn in ("stepIndex", "worthRemembering"):
        # Non-greedy to the first "}\n" — handles the one-line stepIndex and the multi-line one.
        parts.append(re.search(r"function " + fn + r"\(.*?\}\n", script, re.DOTALL).group(0))
    probe = r"""
      console.log(JSON.stringify({
        wrapForward: [stepIndex(2, 1, 3), stepIndex(2, 1, 3) === 0],   // 2 -> wraps to 0
        wrapBack: stepIndex(0, -1, 3),                                  // 0 -> wraps to 2
        stepMid: stepIndex(0, 1, 3),
        finishedNotSaved: worthRemembering(true, 600, 0),               // ended -> never
        openingNotSaved: worthRemembering(false, 3, 0),                 // <= MIN_RESUME_S -> no
        normalSaved: worthRemembering(false, 600, 0),                   // mid-play -> yes
        offerNotClobbered: worthRemembering(false, 2, 2400),            // below a standing offer -> no
        pastOfferSaved: worthRemembering(false, 2500, 2400)             // played past the offer -> yes
      }));
    """
    source = tmp_path / "resume.js"
    source.write_text("\n".join(parts) + "\n" + probe, encoding="utf-8")
    result = subprocess.run([node, str(source)], capture_output=True, text=True, check=False)
    assert result.returncode == 0, result.stderr
    out = json.loads(result.stdout)
    assert out["wrapForward"] == [0, True] and out["wrapBack"] == 2 and out["stepMid"] == 1, "the cursor wraps at both ends"
    assert out["finishedNotSaved"] is False, "a finished recording is not remembered"
    assert out["openingNotSaved"] is False, "a position in the opening seconds is not remembered"
    assert out["normalSaved"] is True, "a mid-play position is remembered"
    assert out["offerNotClobbered"] is False, "a brief replay below a standing resume offer does not overwrite it"
    assert out["pastOfferSaved"] is True, "once played past the offer, the position is remembered again"


def test_recording_page_wires_the_match_cursor():
    # The search box reports the cursor as "k / n", steps with the ‹/› buttons and Enter
    # (Shift+Enter back), wrapping, and the stepped match carries a single `.current` highlight
    # moved across both views. The buttons are disabled while a search has no matches.
    page = render_video_page(a_document(), "clip.mp4", "t")
    script = script_of(page)
    style = re.search(r"<style>\n(.*?)\n</style>", page, re.DOTALL).group(1)
    assert '(cursor + 1) + " / " + matches.length' in script, "the counter reads k / n"
    assert 'class: "nav"' in script and '"aria-label": "Previous match"' in script and '"aria-label": "Next match"' in script, "labelled prev/next buttons"
    assert "cursor = stepIndex(cursor, delta, matches.length)" in script, "the cursor steps through the wrapping helper"
    assert 'prevBtn.addEventListener("click", function () { step(-1); })' in script, "prev steps back"
    assert 'nextBtn.addEventListener("click", function () { step(1); })' in script, "next steps forward"
    assert "step(e.shiftKey ? -1 : 1)" in script, "Enter steps forward, Shift+Enter back"
    assert "prevBtn.disabled = nextBtn.disabled = !matches.length" in script, "the nav is disabled with no matches"
    assert ".cue.current" in style and ".seg.current" in style, "the current match is styled in both views"
    assert script.count("function setCurrent(") == 1, "one cursor highlight, moved (not copied per view)"
    # Stepping to a match decouples play-follow, so a timeupdate during playback does not snap the
    # view off the match the reader is on.
    assert re.search(r"function revealCursor\(\)[^}]*follow\(false\);\s*scrollToCursor\(\);", script, re.DOTALL), "revealing a match decouples play-follow"


def test_recording_page_search_uses_the_shared_fuzzy_matcher():
    # Both the filtering and the highlighting go through the shared matcher, not a private
    # substring scan, so the fuzzy behavior is identical on both pages.
    video = script_of(render_video_page(a_document(), "clip.mp4", "t"))
    collection = script_of(render_collection_page([CollectionEntry("L1", "a.mp4", "a.html", a_document())], "C"))
    assert "toLowerCase().indexOf" not in video, "no leftover case-insensitive substring search"
    assert video.count("function searchRanges(") == 1 and video.count("function markRanges(") == 1, "one matcher, one highlighter"
    # Each page filters with searchRanges and highlights with markRanges.
    assert "var r = searchRanges(tokens[i], terms)" in video, "the recording page filters through the matcher"
    assert "var ranges = searchRanges(v.tok[ci], terms)" in collection, "the overview filters through the matcher"
    assert video.count("markRanges(") >= 3, "line, full-text, and snippet highlights all go through markRanges"


def test_j_key_jumps_to_playing_through_the_one_listener_and_a_shared_hook():
    # `j` is wired in the single global keydown listener (not a second one), guarded so it only
    # acts where the page registered keyHooks.jump (the recording page), and it runs the same
    # jumpToPlaying the three buttons do — one behavior, several triggers.
    script = script_of(render_video_page(a_document(), "clip.mp4", "t"))
    assert script.count('document.addEventListener("keydown"') == 1, "still one global keydown listener"
    assert 'if (e.key === "j" || e.key === "J") { if (keyHooks.jump)' in script, "j is handled in that listener, gated on the hook"
    assert "function jumpToPlaying()" in script and "player.keyHooks.jump = jumpToPlaying" in script, "the key runs the shared jump behavior"
    assert 'jumps.forEach(function (b) { b.addEventListener("click", jumpToPlaying); })' in script, "the buttons run the same function"
    assert '["J", "Jump to playing"]' in script and '"Next / previous match"' in script, "the help popover lists the new keys"


def test_recording_page_remembers_and_offers_to_resume_the_position():
    # Playback position is saved best-effort to localStorage, keyed by the page's own path (so
    # two file:// pages do not collide), every access guarded so disabled storage just means no
    # memory. On reopening, a dismissable chip offers to resume; a #t= deep-link wins over it,
    # and finishing the recording forgets the position.
    page = render_video_page(a_document(), "clip.mp4", "t")
    script = script_of(page)
    style = re.search(r"<style>\n(.*?)\n</style>", page, re.DOTALL).group(1)
    assert 'POS_KEY = "lecture-pos:" + location.pathname + "|" + data.video' in script, "the key includes the page path"
    assert "try { localStorage.setItem(POS_KEY, String(Math.floor(t))); } catch (err) {}" in script, "the save is guarded"
    assert "var v = localStorage.getItem(POS_KEY); return v == null ? null : parseFloat(v); } catch (err) { return null; }" in script, "the read is guarded and degrades to no memory"
    assert "try { localStorage.removeItem(POS_KEY); } catch (err) {}" in script, "the clear is guarded"
    assert "Math.abs(t - lastSaved) >= SAVE_THROTTLE_S" in script, "writes are throttled, not one per timeupdate"
    assert 'window.addEventListener("pagehide"' in script and '"visibilitychange"' in script, "position is saved on the way out too"
    assert 'videoEl.addEventListener("ended", clearPos)' in script, "a finished recording forgets its position"
    # The on-the-way-out saves go through rememberPos, which skips a finished recording (so `ended`
    # is not undone by a pagehide re-save at the end) and skips a position still in the opening
    # seconds (so opening and closing without playing cannot overwrite a good saved position).
    assert "window.addEventListener(\"pagehide\", rememberPos)" in script, "pagehide saves through the guard"
    assert "function rememberPos() { if (worthRemembering(videoEl.ended, videoEl.currentTime, resumeOffer)) savePos(videoEl.currentTime); }" in script, "the exit save goes through the worthRemembering policy"
    assert "worthRemembering(videoEl.ended, t, resumeOffer) && Math.abs(t - lastSaved) >= SAVE_THROTTLE_S" in script, "the throttled save also goes through the policy"
    assert "function showResumeChip(t)" in script and 'text: "Resume at " + clock(t)' in script, "a resume chip labelled with the time"
    assert ".resume" in style and ".resume .go" in style, "the chip is styled"
    assert re.search(r"if \(opened != null\) \{.*?\}\s*else \{ var saved = loadPos\(\);", script, re.DOTALL), "a deep-link wins over a saved position"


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
