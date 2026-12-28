"""Render a transcript into a self-contained HTML viewer. Knows the viewer's HTML, CSS, and
JavaScript, and nothing of files or faster-whisper: it takes parsed cues and returns a
string. The command-line builder (`viewer_cli`) reads the `.vtt`, calls a function here, and
writes the result.

Two pages are produced. `render_video_page` is one recording: the transcript on the left
with a line-by-line and a full-text view, search, and play-follow; the player on the right;
every line clicks to seek. `render_collection_page` is one folder of recordings: a search
box over every transcript, results that play in a shared player, and a link to each
recording's own page.

The page is self-contained: all CSS and script are inline and the transcript is embedded as
inline JSON, so it opens straight from disk on any operating system and keeps working when
it is moved next to its video. It references the video only by the relative name given, so
moving the video and the page together keeps the link valid.

The transcript text and the video name are untrusted (the media and any hand-made `.vtt`
are), so the page defends against two injections. The JSON escapes `<` to keep a
`</script>` in the text from ending the data block, and the script writes that text to the
page only through `textContent`, never as HTML. Every video and page reference is turned
into a scheme-less relative URL (`_relative_url`), so a file named `javascript:…` or
`data:…` cannot become a link that runs script when clicked."""

from __future__ import annotations

import html
import json
from dataclasses import dataclass
from urllib.parse import quote

from .transcript import VttDocument

# Decimal places kept on a cue time in the inlined JSON: milliseconds, matching the
# `.mmm` precision of the WebVTT timestamps the cues were read from.
_CUE_TIME_DECIMALS = 3


@dataclass(frozen=True)
class CollectionEntry:
    """One recording on a collection page: its display title, the relative path to its video
    and to its own per-video page (both from the collection page's own location), and its
    parsed transcript."""

    title: str
    video: str
    page: str
    document: VttDocument


def render_video_page(document: VttDocument, video_name: str, title: str) -> str:
    """The viewer for one recording. `video_name` is the video's path relative to the page
    (its bare filename when they are siblings); `title` is the page heading."""
    data = {
        "kind": "video",
        "title": title,
        "video": _relative_url(video_name),
        "cues": _video_cues(document),
    }
    return _page(title, data)


def render_collection_page(entries: list[CollectionEntry], title: str) -> str:
    """The searchable overview for a folder of recordings."""
    data = {
        "kind": "collection",
        "title": title,
        "videos": [
            {
                "title": entry.title,
                "video": _relative_url(entry.video),
                "page": _relative_url(entry.page),
                "cues": [
                    {"s": round(c.start, _CUE_TIME_DECIMALS), "t": c.text}
                    for c in entry.document.cues
                ],
            }
            for entry in entries
        ],
    }
    return _page(title, data)


def _relative_url(relative_path: str) -> str:
    """A scheme-less, percent-encoded relative URL for a sibling or sub-path reference. Each
    path segment is encoded (so a `:` in a filename cannot read as a URL scheme) and the
    whole is prefixed with `./`, so a file named `javascript:alert(1).mp4` becomes a plain
    relative path a browser follows to a file, never a `javascript:`/`data:` URL that would
    run when the link is clicked."""
    return "./" + "/".join(quote(segment) for segment in relative_path.split("/"))


def _video_cues(document: VttDocument) -> list[dict[str, object]]:
    """The cues as the page's script reads them: start (`s`), end (`e`), text (`t`), the
    section heading (`h`) on the cue that begins a section — with `hl` (3) marking a
    sub-heading, absent for a level-2 heading — and `p` (true) on a cue that opens a new
    paragraph in the full-text view. Play-follow and seeking key off start; end is carried
    only to size the gap that also breaks paragraphs in the full-text view."""
    heading_at = {heading.start: heading for heading in document.headings}
    paragraph_at = frozenset(document.paragraph_starts)
    cues: list[dict[str, object]] = []
    for cue in document.cues:
        item: dict[str, object] = {
            "s": round(cue.start, _CUE_TIME_DECIMALS),
            "e": round(cue.end, _CUE_TIME_DECIMALS),
            "t": cue.text,
        }
        heading = heading_at.get(cue.start)
        if heading is not None:
            item["h"] = heading.text
            if heading.level != 2:
                item["hl"] = heading.level
        if cue.start in paragraph_at:
            item["p"] = True
        cues.append(item)
    return cues


def _page(title: str, data: dict[str, object]) -> str:
    """Assemble one HTML page: the head, the inline stylesheet, an empty root the script
    fills, the transcript as inline JSON, and the script. `<` in the JSON is escaped so a
    `</script>` inside the transcript text cannot end the data block early."""
    payload = json.dumps(data, ensure_ascii=False).replace("<", "\\u003c")
    return (
        "<!doctype html>\n"
        '<html lang="en">\n<head>\n<meta charset="utf-8">\n'
        '<meta name="viewport" content="width=device-width, initial-scale=1">\n'
        f"<title>{html.escape(title)}</title>\n"
        f"<style>\n{_CSS}\n</style>\n</head>\n<body>\n"
        '<div id="app"></div>\n'
        f'<script type="application/json" id="data">{payload}</script>\n'
        f"<script>\n{_JS}\n</script>\n</body>\n</html>\n"
    )


_CSS = """\
:root {
  --bg: #fafaf9; --card: #ffffff; --text: #1c1917; --muted: #78716c;
  --border: #e7e5e4; --accent: #2563eb; --accent-bg: #eff6ff; --mark: #fde68a; --mark-text: #1c1917;
}
@media (prefers-color-scheme: dark) {
  :root {
    --bg: #1c1917; --card: #292524; --text: #f5f5f4; --muted: #a8a29e;
    --border: #44403c; --accent: #60a5fa; --accent-bg: #1e293b; --mark: #78561b; --mark-text: #f5f5f4;
  }
}
* { box-sizing: border-box; }
html, body { height: 100%; margin: 0; }
body {
  background: var(--bg); color: var(--text);
  font: 16px/1.6 -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Helvetica Neue", sans-serif;
}
#app { display: grid; grid-template-columns: minmax(320px, 1fr) 8px minmax(400px, 1.3fr); height: 100vh; }

.pane { height: 100vh; overflow-y: auto; }
/* The transcript text scales with --tscale (ctrl/pinch + wheel zoom); inner sizes are em so
   they scale together. The video pane keeps its own size. */
#left { padding: 24px 24px 64px; font-size: calc(16px * var(--tscale, 1)); }
#left h1 { font-size: 1.5em; margin: 0 0 16px; }

.toolbar { display: flex; flex-wrap: wrap; gap: 10px; align-items: center;
  position: sticky; top: 0; background: var(--bg); padding: 8px 0 12px; border-bottom: 1px solid var(--border);
  margin-bottom: 16px; z-index: 1; }
.views { display: inline-flex; border: 1px solid var(--border); border-radius: 8px; overflow: hidden; }
.views button { border: 0; background: var(--card); color: var(--text); padding: 6px 12px; font: inherit; cursor: pointer; }
/* The one "active/engaged" look shared by every toggle: the view switch, the speed buttons,
   and the decoupled jump button. */
.views button.active, .ctl.speed.active, .jump.off { background: var(--accent); color: #fff; border-color: var(--accent); }
input[type="search"] { flex: 1; min-width: 140px; padding: 7px 10px; font: inherit;
  color: var(--text); background: var(--card); border: 1px solid var(--border); border-radius: 8px; }
.count { color: var(--muted); font-size: 13px; white-space: nowrap; font-variant-numeric: tabular-nums; }

/* Match navigation on the recording page: the "k / n" counter between a previous and a next
   button. The buttons are disabled (dimmed, no pointer) when a search has no matches. */
.matchnav { display: inline-flex; align-items: center; gap: 4px; flex: none; }
.nav { width: 28px; height: 30px; border: 1px solid var(--border); border-radius: 6px;
  background: var(--card); color: var(--text); font: inherit; font-size: 16px; line-height: 1; cursor: pointer; }
.nav:hover:not(:disabled) { border-color: var(--accent); color: var(--accent); }
.nav:disabled { opacity: 0.4; cursor: default; }

/* The "?" shortcuts button and the popover it toggles. The popover is absolutely placed
   against the sticky toolbar (its positioned ancestor), dropping below the button's side. */
.help { flex: none; width: 32px; height: 32px; border: 1px solid var(--border); border-radius: 8px;
  background: var(--card); color: var(--text); font: inherit; font-weight: 600; cursor: pointer; }
.help:hover { border-color: var(--accent); color: var(--accent); }
.help-panel { position: absolute; top: 100%; right: 0; margin-top: 6px; z-index: 3; min-width: 224px;
  background: var(--card); border: 1px solid var(--border); border-radius: 10px; padding: 10px 12px;
  box-shadow: 0 6px 24px rgba(0, 0, 0, 0.18); }
.help-panel.hidden { display: none; }
.help-title { font-weight: 600; margin-bottom: 8px; }
.help-row { display: flex; justify-content: space-between; gap: 16px; padding: 3px 0; }
.help-row kbd { flex: none; font: inherit; font-size: 0.85em; color: var(--accent); background: var(--accent-bg);
  border: 1px solid var(--border); border-radius: 6px; padding: 1px 7px; }

.body.hidden { display: none; }
.heading { font-size: 1.125em; margin: 28px 0 8px; padding-bottom: 6px; border-bottom: 1px solid var(--border); }
.heading:first-child { margin-top: 0; }
/* A sub-heading is subordinate to its section heading. */
.heading.subheading { font-size: 1em; font-weight: 600; margin: 18px 0 6px; padding-bottom: 0; border-bottom: 0; color: var(--muted); }

.cue { display: flex; gap: 10px; padding: 3px 6px; border-radius: 6px; cursor: pointer; align-items: baseline; }
.cue:hover { background: var(--accent-bg); }
.cue.active { background: var(--accent-bg); box-shadow: inset 3px 0 0 var(--accent); }
a.ts { flex: none; font-variant-numeric: tabular-nums; font-weight: 600; font-size: 0.85em;
  color: var(--accent); background: var(--accent-bg); text-decoration: none; padding: 0 7px; border-radius: 6px; }
a.ts:hover { text-decoration: underline; }
.cue .txt { flex: 1; }

#text { font-size: 1.0625em; }
#text .para { margin: 0 0 14px; }
.seg { cursor: pointer; border-radius: 3px; }
.seg:hover { background: var(--accent-bg); }
.seg.active { background: var(--accent-bg); box-shadow: inset 0 -2px 0 var(--accent); }
.cue.match, .result { scroll-margin: 80px; }
mark { background: var(--mark); color: var(--mark-text); border-radius: 3px; }
/* The match the cursor is on, outlined so it reads over a playing (.active) line too. */
.cue.current { outline: 2px solid var(--accent); outline-offset: -2px; }
.seg.current { outline: 2px solid var(--accent); outline-offset: -1px; border-radius: 3px; }

.player { padding: 20px; display: flex; flex-direction: column; gap: 10px; }
video { width: 100%; max-height: calc(100vh - 170px); background: #000; border-radius: 10px; }
.now { color: var(--muted); font-size: 14px; min-height: 1.4em; font-variant-numeric: tabular-nums; }

/* The dismissable "Resume at 12:34" bar under the video, shown on reopening a recording that
   has a remembered position. Resume plays from there; the x closes it. */
.resume { display: flex; align-items: center; gap: 10px; padding: 6px 10px; font-size: 14px;
  background: var(--accent-bg); color: var(--text); border: 1px solid var(--accent); border-radius: 8px; }
.resume .go { border: 0; background: var(--accent); color: #fff; border-radius: 6px; padding: 4px 12px; font: inherit; cursor: pointer; }
.resume .x { margin-left: auto; border: 0; background: none; color: var(--muted); font: inherit; font-size: 18px; line-height: 1; cursor: pointer; padding: 0 4px; }

/* The controls row under the video: a picture-in-picture toggle, the playback-speed buttons
   (also keys 1..5; the active rate is highlighted), and, on a recording page, a jump button. */
.controls { display: flex; flex-wrap: wrap; gap: 6px; align-items: center; }
.ctl { border: 1px solid var(--border); background: var(--card); color: var(--text);
  border-radius: 6px; padding: 6px 12px; font: inherit; font-size: 15px; cursor: pointer; font-variant-numeric: tabular-nums; }
.ctl.pip { display: inline-flex; align-items: center; justify-content: center; padding: 6px 10px; }
.ctl.pip svg { display: block; }

/* The draggable divider between the panes; it is the grid's middle column. */
.splitter { background: var(--border); cursor: col-resize; }
.splitter:hover, .splitter:active { background: var(--accent); }

/* "Jump to playing": muted while the transcript follows playback, highlighted (.off) once a
   manual scroll has decoupled them, to invite a click back to the playing cue. */
.jump { border: 1px solid var(--border); background: var(--card); color: var(--muted);
  border-radius: 8px; padding: 6px 12px; font: inherit; cursor: pointer; white-space: nowrap; }
/* The third jump button spans the foot of the transcript column. */
.jump-bottom { display: block; width: 100%; margin-top: 24px; }

.vid { padding: 10px 0; border-bottom: 1px solid var(--border); display: flex; justify-content: space-between; gap: 12px; }
.linklike { border: 0; background: none; color: var(--accent); font: inherit; font-weight: 600; padding: 0; cursor: pointer; text-align: left; }
.linklike:hover { text-decoration: underline; }
a.open { color: var(--muted); font-size: 13px; text-decoration: none; white-space: nowrap; }
a.open:hover { text-decoration: underline; }
.group { margin-bottom: 20px; }
.group-title { font-weight: 600; margin: 14px 0 6px; }
.result { display: flex; gap: 10px; padding: 4px 6px; border-radius: 6px; cursor: pointer; align-items: baseline; }
.result:hover { background: var(--accent-bg); }
.result .snip { flex: 1; }

@media (max-width: 820px) {
  #app { display: block; height: auto; }
  .pane { height: auto; overflow: visible; }
  .player { position: sticky; top: 0; background: var(--bg); border-bottom: 1px solid var(--border); z-index: 2; }
  video { max-height: 40vh; }
  .splitter { display: none; }
}
"""


# The page behavior. One script serves both pages and branches on the inlined data's `kind`.
# All transcript text reaches the DOM through `textContent` (never innerHTML), so untrusted
# text cannot inject markup; `markRanges()` builds highlight spans the same safe way.
_JS = """\
(function () {
  "use strict";
  var data = JSON.parse(document.getElementById("data").textContent);
  var app = document.getElementById("app");
  var videoEl = null, currentVideo = null;
  var GAP = 2.0; // seconds of silence that starts a new paragraph in the full-text view

  function clock(sec) {
    sec = Math.max(0, Math.floor(sec || 0));
    var h = Math.floor(sec / 3600), m = Math.floor((sec % 3600) / 60), s = sec % 60;
    var ss = String(s).padStart(2, "0");
    return h ? h + ":" + String(m).padStart(2, "0") + ":" + ss : m + ":" + ss;
  }

  function el(tag, props, kids) {
    var n = document.createElement(tag);
    if (props) for (var k in props) {
      if (k === "class") n.className = props[k];
      else if (k === "text") n.textContent = props[k];
      else if (k === "html") throw new Error("no html");
      else if (k.indexOf("data-") === 0 || k.indexOf("aria-") === 0 || k === "href" ||
               k === "type" || k === "placeholder" || k === "title" || k === "role")
        n.setAttribute(k, props[k]);
      else n[k] = props[k];
    }
    if (kids) kids.forEach(function (c) {
      n.appendChild(typeof c === "string" ? document.createTextNode(c) : c);
    });
    return n;
  }

  // An SVG element built from trusted constant attributes only (see the untrusted-input
  // rule: a new DOM sink takes numbers/constants, never transcript text or a filename).
  var SVG_NS = "http://www.w3.org/2000/svg";
  function svg(tag, attrs, kids) {
    var n = document.createElementNS(SVG_NS, tag);
    if (attrs) for (var k in attrs) n.setAttribute(k, attrs[k]);
    if (kids) kids.forEach(function (c) { n.appendChild(c); });
    return n;
  }

  // The picture-in-picture glyph: an outer screen with an inset in its corner.
  function pipIcon() {
    return svg("svg", { viewBox: "0 0 24 24", width: "18", height: "18", "aria-hidden": "true", focusable: "false", fill: "none" }, [
      svg("rect", { x: "2", y: "4", width: "20", height: "16", rx: "2", stroke: "currentColor", "stroke-width": "2" }),
      svg("rect", { x: "12", y: "11", width: "8", height: "6", rx: "1", fill: "currentColor" })
    ]);
  }

  // Esc blurs a focused search box — the counterpart to Cmd/Ctrl+K, which focuses it. Wired on
  // the input itself because the page-global keydown yields to a focused field before acting.
  function blurOnEscape(input) {
    input.addEventListener("keydown", function (e) { if (e.key === "Escape") input.blur(); });
  }

  // Search matching, shared by both pages: accent- and punctuation-insensitive, with bounded
  // typo tolerance. A query matches a text when every query term matches some whole word of the
  // text, so a multi-word query finds all its words in any order. A term matches a word when the
  // folded term is a substring anywhere in the folded word (a prefix or part typed so far), or their
  // edit distance is within a cap that grows with the term's length (termTol): a term of three
  // characters or fewer must match exactly. searchRanges returns
  // the character ranges to highlight in the ORIGINAL (untrusted) text, or null when it does not
  // match; a range is always a whole word, so it maps back to the text by offset and markRanges
  // renders it through textContent, never as HTML.
  // A word is a run of Unicode letters/digits, keeping an apostrophe between two such runs so a
  // contraction ("don't") stays one word; any other character splits.
  var WORD_RE = /[\\p{L}\\p{N}]+(?:['\\u2019][\\p{L}\\p{N}]+)*/gu;
  function fold(s) {
    // Lowercase, drop diacritics (NFD splits a letter from its combining marks, which the range
    // removes, so "Uber" and "Über" fold alike), and drop apostrophes so "don't" folds to "dont".
    return s.toLowerCase().normalize("NFD").replace(/[\\u0300-\\u036f]/g, "").replace(/['\\u2019]/g, "");
  }
  function tokenize(text) { // the text's words as { s, e, n }: original start, original end, folded
    var toks = [], m;
    WORD_RE.lastIndex = 0;
    while ((m = WORD_RE.exec(text))) toks.push({ s: m.index, e: m.index + m[0].length, n: fold(m[0]) });
    return toks;
  }
  function queryTerms(q) { return tokenize(q).map(function (t) { return t.n; }); }
  function termTol(len) { return len <= 3 ? 0 : len <= 6 ? 1 : 2; }
  // Optimal string alignment distance (Levenshtein plus adjacent transposition as one edit, so a
  // swapped pair of letters, the commonest typo, costs one), capped: it returns true when the
  // distance is within cap, and bails out of a row that already exceeds it so a far pair is cheap.
  function editWithin(a, b, cap) {
    var al = a.length, bl = b.length;
    if (Math.abs(al - bl) > cap) return false;
    var prev2 = [], prev = [], cur = [], i, j;
    for (j = 0; j <= bl; j++) prev[j] = j;
    for (i = 1; i <= al; i++) {
      cur[0] = i;
      var best = i;
      for (j = 1; j <= bl; j++) {
        var cost = a.charCodeAt(i - 1) === b.charCodeAt(j - 1) ? 0 : 1;
        var v = Math.min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + cost);
        if (i > 1 && j > 1 && a.charCodeAt(i - 1) === b.charCodeAt(j - 2) && a.charCodeAt(i - 2) === b.charCodeAt(j - 1))
          v = Math.min(v, prev2[j - 2] + 1);
        cur[j] = v;
        if (v < best) best = v;
      }
      if (best > cap) return false; // the whole row is already past the cap, so the end will be too
      prev2 = prev.slice(); prev = cur.slice();
    }
    return prev[bl] <= cap;
  }
  function termMatchesWord(term, word) {
    // A folded term found anywhere in the folded word matches (a prefix typed so far,
    // "transf" -> "transformer", or a part, "net" -> "internet"); edit distance (for terms long
    // enough to fuzz) then covers a typo or a longer query ("networks" -> "network").
    if (word.indexOf(term) >= 0) return true;
    var tol = termTol(term.length);
    return tol > 0 && editWithin(term, word, tol);
  }
  function searchRanges(tokens, terms) {
    if (!terms.length) return null;
    var hit = [];
    for (var ti = 0; ti < terms.length; ti++) {
      var any = false;
      for (var wi = 0; wi < tokens.length; wi++) {
        if (termMatchesWord(terms[ti], tokens[wi].n)) { any = true; if (hit.indexOf(wi) < 0) hit.push(wi); }
      }
      if (!any) return null; // every term must appear somewhere, or the text does not match
    }
    // The matched word indices, in order, as ranges. WORD_RE words are separated by at least one
    // non-word character, so the ranges are disjoint and already sorted here — no merging needed.
    hit.sort(function (x, y) { return x - y; });
    return hit.map(function (wi) { return [tokens[wi].s, tokens[wi].e]; });
  }

  // Replace a node's content with `text`, wrapping each highlight range (as searchRanges returns:
  // sorted, non-overlapping, within the text) in a <mark>. Builds text nodes and <mark> elements,
  // so the text is never HTML.
  function markRanges(node, text, ranges) {
    node.textContent = "";
    if (!ranges || !ranges.length) { node.appendChild(document.createTextNode(text)); return; }
    var i = 0;
    ranges.forEach(function (r) {
      if (r[0] > i) node.appendChild(document.createTextNode(text.slice(i, r[0])));
      var m = document.createElement("mark");
      m.textContent = text.slice(r[0], r[1]);
      node.appendChild(m);
      i = r[1];
    });
    node.appendChild(document.createTextNode(text.slice(i)));
  }

  // "#t=<seconds>" is a W3C Media Fragments temporal reference the browser seeks the media
  // to; https://www.w3.org/TR/media-frags/#naming-time. The video/page values are already
  // safe relative URLs (see _relative_url in viewer.py), so they are used without further
  // encoding.
  function play(name, seconds) {
    var start = function () {
      if (seconds != null && isFinite(seconds)) videoEl.currentTime = seconds;
      var p = videoEl.play();
      if (p && p.catch) p.catch(function () {});
    };
    if (name !== currentVideo) {
      currentVideo = name;
      videoEl.src = name;
      videoEl.addEventListener("loadedmetadata", start, { once: true });
    } else if (videoEl.readyState < 1) {
      // Same video, but its metadata has not loaded yet (e.g. a #t= deep-link fires on page
      // load): seeking now would be ignored, so wait for metadata, as the src-swap path does.
      videoEl.addEventListener("loadedmetadata", start, { once: true });
    } else {
      start();
    }
  }

  // The seconds in a "#t=<seconds>" fragment on the page URL, or null when there is none.
  function hashSeconds() {
    var m = /[#&]t=(\\d+(?:\\.\\d+)?)/.exec(location.hash);
    return m ? parseFloat(m[1]) : null;
  }

  var RATES = [1, 1.25, 1.5, 1.75, 2];
  var SEEK_STEP = 5; // seconds the arrow keys skip
  var SAVE_THROTTLE_S = 5; // save a playback position at most once per this many seconds of play
  var MIN_RESUME_S = 5; // only remember, and only offer to resume, a position past this many seconds

  // Pure helpers, tested in node (the repo proves pure JS that way). `stepIndex` wraps a cursor
  // over `n` matches. `worthRemembering` is the save policy: remember a position only when it is
  // not the finished end, is past the opening seconds, and is not still at or before a position
  // the resume chip is offering (so ignoring the chip and briefly replaying the start does not
  // discard the offered position).
  function stepIndex(cursor, delta, n) { return (cursor + delta + n) % n; }
  function worthRemembering(ended, t, offered) {
    return !ended && t > MIN_RESUME_S && !(offered && t <= offered);
  }

  // The player pane shared by both pages: the video and a controls row (a picture-in-picture
  // toggle, then the playback-speed buttons). Installs the page's single global keyboard
  // listener: `f` fullscreen, `m`/`p` picture-in-picture, space play/pause, Left/Right seek,
  // digits 1..5 speed, and `j` (jump to playing) when the page has registered `keyHooks.jump`.
  // All ignore keys typed into a field or held with a modifier, so a key typed in the search
  // box is never caught as a shortcut. `extraRows` are page-specific `[key, label]` pairs shown
  // in the shortcuts popover (the recording page lists its jump and match keys; the overview
  // passes none). Returns the pane, the controls row (a recording page appends its jump button
  // to it), the help button and panel, and `keyHooks` for the page to wire `j`; the video is the
  // shared `videoEl`.
  function buildPlayer(extraRows) {
    var right = el("aside", { class: "pane player" });
    var keyHooks = {}; // the page sets keyHooks.jump; `j` calls it only where it is set
    videoEl = el("video", { controls: true, preload: "metadata" });
    var speedBtns = RATES.map(function (r) {
      return el("button", { type: "button", class: "ctl speed", "data-r": r, text: r + "\\u00d7" });
    });
    // Standard Picture-in-Picture, with Safari's webkitSetPresentationMode fallback; the button
    // is shown only where one of them exists (not in Firefox, which has no scriptable PiP).
    var pipOk = !!document.pictureInPictureEnabled ||
      (typeof videoEl.webkitSupportsPresentationMode === "function" && videoEl.webkitSupportsPresentationMode("picture-in-picture"));
    var controlEls = [];
    if (pipOk) {
      var pipBtn = el("button", { type: "button", class: "ctl pip", title: "Picture-in-picture", "aria-label": "Picture-in-picture" });
      pipBtn.appendChild(pipIcon());
      pipBtn.addEventListener("click", togglePip);
      controlEls.push(pipBtn);
    }
    var controls = el("div", { class: "controls" }, controlEls.concat(speedBtns));
    right.appendChild(videoEl);
    right.appendChild(controls);

    function setRate(r) {
      // defaultPlaybackRate too: loading a new src (the collection page's recording switch)
      // resets playbackRate to it, so the chosen rate would otherwise drop back to 1x.
      videoEl.playbackRate = r;
      videoEl.defaultPlaybackRate = r;
      speedBtns.forEach(function (b) { b.classList.toggle("active", parseFloat(b.dataset.r) === r); });
    }
    controls.addEventListener("click", function (e) {
      var b = e.target.closest("button.speed");
      if (b) setRate(parseFloat(b.dataset.r));
    });
    setRate(1);

    // Shortcuts help: a "?" button that toggles a popover listing the keys. Its rows mirror
    // the shortcuts wired in the keydown listener below; the picture-in-picture row shows only
    // where pipOk holds, the same gate as the button and its m/p keys.
    var SHORTCUTS = [["Space", "Play / pause"], ["\\u2190 / \\u2192", "Back / forward 5s"], ["F", "Fullscreen"]];
    if (pipOk) SHORTCUTS.push(["M / P", "Picture-in-picture"]);
    SHORTCUTS.push(["1 \\u2013 5", "Playback speed"]);
    if (extraRows) extraRows.forEach(function (r) { SHORTCUTS.push(r); });
    SHORTCUTS.push(["\\u2318 / Ctrl + K", "Search"], ["Ctrl + scroll", "Zoom text"], ["?", "This help"]);
    var helpBtn = el("button", { type: "button", class: "help", title: "Keyboard shortcuts", "aria-label": "Keyboard shortcuts", "aria-expanded": "false", "aria-controls": "shortcuts-help", text: "?" });
    var helpPanel = el("div", { class: "help-panel hidden", id: "shortcuts-help" },
      [el("div", { class: "help-title", text: "Keyboard shortcuts" })].concat(SHORTCUTS.map(function (s) {
        return el("div", { class: "help-row" }, [el("kbd", { text: s[0] }), el("span", { text: s[1] })]);
      })));
    function setHelp(open) {
      helpPanel.classList.toggle("hidden", !open);
      helpBtn.setAttribute("aria-expanded", open ? "true" : "false");
    }
    helpBtn.addEventListener("click", function (e) { e.stopPropagation(); setHelp(helpPanel.classList.contains("hidden")); });
    // A click anywhere outside the open popover (and not on its button) closes it.
    document.addEventListener("click", function (e) {
      if (!helpPanel.classList.contains("hidden") && !helpPanel.contains(e.target) && e.target !== helpBtn) setHelp(false);
    });

    function toggleFullscreen() {
      if (document.fullscreenElement || document.webkitFullscreenElement) {
        var exit = document.exitFullscreen || document.webkitExitFullscreen;
        if (exit) exit.call(document);
      } else {
        // webkitEnterFullscreen is iOS Safari's video-only fullscreen (no element API there).
        var req = videoEl.requestFullscreen || videoEl.webkitRequestFullscreen || videoEl.webkitEnterFullscreen;
        if (req) { var p = req.call(videoEl); if (p && p.catch) p.catch(function () {}); }
      }
    }
    function togglePip() {
      try {
        if (document.pictureInPictureElement || videoEl.webkitPresentationMode === "picture-in-picture") {
          if (document.exitPictureInPicture) { document.exitPictureInPicture().catch(function () {}); }
          else if (videoEl.webkitSetPresentationMode) { videoEl.webkitSetPresentationMode("inline"); }
        } else if (videoEl.requestPictureInPicture) {
          videoEl.requestPictureInPicture().catch(function () {});
        } else if (videoEl.webkitSetPresentationMode) {
          videoEl.webkitSetPresentationMode("picture-in-picture");
        }
      } catch (err) { /* no video track, or PiP disallowed */ }
    }
    function playPause() {
      // play() returns a promise in modern browsers (undefined in old ones); ignore a reject.
      if (videoEl.paused) { var p = videoEl.play(); if (p && p.catch) p.catch(function () {}); }
      else { videoEl.pause(); }
    }
    document.addEventListener("keydown", function (e) {
      var a = document.activeElement;
      if (a && (a.tagName === "INPUT" || a.tagName === "TEXTAREA")) return;
      // Cmd/Ctrl+K focuses the search box. A deliberate modifier shortcut, so it is handled
      // before the modifier-yield below (the one exception to that guard).
      if ((e.metaKey || e.ctrlKey) && !e.altKey && (e.key === "k" || e.key === "K")) {
        e.preventDefault();
        var box = document.getElementById("search");
        if (box) { box.focus(); box.select(); }
        return;
      }
      if (e.metaKey || e.ctrlKey || e.altKey) return;
      if (e.key === "Escape") { setHelp(false); return; }
      if (e.key === "?") { e.preventDefault(); setHelp(helpPanel.classList.contains("hidden")); return; }
      if (e.key === "f" || e.key === "F") { e.preventDefault(); toggleFullscreen(); return; }
      // `j` jumps the transcript back to the playing cue, but only on a page that registered the
      // hook (the recording page); elsewhere it is left to the browser, so it stays typeable.
      if (e.key === "j" || e.key === "J") { if (keyHooks.jump) { e.preventDefault(); keyHooks.jump(); } return; }
      // The m/p keys mirror the PiP button, so they act only where it is shown.
      if (pipOk && (e.key === "m" || e.key === "M" || e.key === "p" || e.key === "P")) { e.preventDefault(); togglePip(); return; }
      // Space and the arrows drive the video. Yield to a focused <video> (it handles them
      // natively and identically, so acting here too would double it) and, on the overview
      // before a recording is loaded, to the browser so its results list still scrolls.
      var mediaKey = e.key === " " || e.key === "ArrowLeft" || e.key === "ArrowRight";
      if (mediaKey && (a === videoEl || !videoEl.src)) return;
      if (e.key === " ") { e.preventDefault(); playPause(); return; }
      // Seek; the browser clamps currentTime to [0, duration].
      if (e.key === "ArrowLeft") { e.preventDefault(); videoEl.currentTime = videoEl.currentTime - SEEK_STEP; return; }
      if (e.key === "ArrowRight") { e.preventDefault(); videoEl.currentTime = videoEl.currentTime + SEEK_STEP; return; }
      // Digits 1..RATES.length pick a rate; a higher digit is left for the browser.
      var d = parseInt(e.key, 10);
      if (d >= 1 && d <= RATES.length) { e.preventDefault(); setRate(RATES[d - 1]); }
    });

    return { right: right, controls: controls, helpBtn: helpBtn, helpPanel: helpPanel, keyHooks: keyHooks };
  }

  // Pane-size limits. Keep equal to #app's grid-template-columns in the CSS (left minmax 320,
  // divider 8px, right minmax 400): a drag clamps to the same minimums the default layout
  // declares, so neither pane can be dragged below them.
  var LEFT_MIN = 320, RIGHT_MIN = 400, SPLITTER_PX = 8;

  // The left-column width for a target x within a container of the given width, clamped so the
  // right pane keeps its minimum; null when even the two minimums do not fit (keep the default).
  function clampLeft(x, width) {
    var max = width - RIGHT_MIN - SPLITTER_PX;
    return max < LEFT_MIN ? null : Math.min(max, Math.max(LEFT_MIN, x));
  }

  // The drag handle between the panes, laid out as the grid's middle column. Dragging fixes the
  // left column's width; the video, sized to its pane, resizes with it. The CSS owns the default
  // ratio (used until the first drag, and restored when a shrunk window no longer fits a fixed
  // width); on the narrow stacked layout the handle is hidden (see the CSS).
  function buildSplitter() {
    var splitter = el("div", { class: "splitter" });
    var leftWidth = null; // px once dragged; null keeps the CSS default ratio
    function apply() {
      if (leftWidth != null) app.style.gridTemplateColumns = leftWidth + "px " + SPLITTER_PX + "px 1fr";
      else app.style.removeProperty("grid-template-columns");
    }
    splitter.addEventListener("pointerdown", function (e) {
      e.preventDefault();
      // Capture the pointer so the drag still receives move and the release even when the
      // cursor leaves the window; without it a button released off-screen never ends the drag.
      if (splitter.setPointerCapture) splitter.setPointerCapture(e.pointerId);
      var move = function (ev) {
        var rect = app.getBoundingClientRect();
        var w = clampLeft(ev.clientX - rect.left, rect.width);
        if (w != null) { leftWidth = w; apply(); }
      };
      var up = function () {
        splitter.removeEventListener("pointermove", move);
        splitter.removeEventListener("pointerup", up);
        splitter.removeEventListener("pointercancel", up);
      };
      splitter.addEventListener("pointermove", move);
      splitter.addEventListener("pointerup", up);
      splitter.addEventListener("pointercancel", up);
    });
    // Re-clamp a fixed width when the window changes, so it never squeezes the video below its
    // minimum; drop back to the default ratio when the panes no longer fit.
    window.addEventListener("resize", function () {
      if (leftWidth == null) return;
      leftWidth = clampLeft(leftWidth, app.getBoundingClientRect().width);
      apply();
    });
    return splitter;
  }

  // Append the transcript pane, the drag handle, and the player pane to the grid, and enable
  // transcript text zoom. The shared tail of both page builders.
  function mountPanes(left, right) {
    app.appendChild(left);
    app.appendChild(buildSplitter());
    app.appendChild(right);
    addZoom(left);
  }

  // Ctrl (or trackpad pinch) + wheel anywhere on the page scales the left pane's text (the
  // transcript, or the overview's results), like zooming a PDF, without touching the video.
  // Only this gesture suppresses the browser's own page zoom; it is on the document, not the
  // left pane, so it works over the video too.
  function addZoom(left) {
    var scale = 1;
    document.addEventListener("wheel", function (e) {
      if (!e.ctrlKey) return;
      e.preventDefault();
      scale = Math.min(3, Math.max(0.6, scale + (e.deltaY < 0 ? 0.1 : -0.1)));
      left.style.setProperty("--tscale", scale.toFixed(2));
    }, { passive: false });
  }

  function buildVideoPage() {
    document.title = data.title || data.video;
    // `following` is play-follow: while true, each timeupdate auto-scrolls the transcript to
    // the playing cue. The wheel/touch and jump listeners below flip it.
    var cues = data.cues, lineEls = [], textEls = [], activeIdx = -1, view = "lines", following = true;
    // Each cue's words, folded once up front, so a keystroke only re-matches, never re-tokenizes.
    var tokens = cues.map(function (c) { return tokenize(c.t); });

    var left = el("main", { id: "left", class: "pane" });
    left.appendChild(el("h1", { text: data.title || data.video }));

    var btnLines = el("button", { type: "button", text: "Lines", "data-view": "lines" });
    var btnText = el("button", { type: "button", text: "Full text", "data-view": "text" });
    var views = el("div", { class: "views" }, [btnLines, btnText]);
    var search = el("input", { id: "search", type: "search", placeholder: "Search transcript" });
    blurOnEscape(search);
    // The match cursor: a previous button, a "k / n" counter, and a next button. The buttons
    // step the cursor; it is disabled while a search has no matches.
    var prevBtn = el("button", { type: "button", class: "nav", text: "\\u2039", title: "Previous match", "aria-label": "Previous match" });
    var nextBtn = el("button", { type: "button", class: "nav", text: "\\u203a", title: "Next match", "aria-label": "Next match" });
    var count = el("span", { class: "count", "aria-live": "polite" }); // a screen reader announces the match count / "k / n"
    var matchNav = el("div", { class: "matchnav" }, [prevBtn, count, nextBtn]);
    var jumpTop = el("button", { type: "button", class: "jump", text: "Jump to playing" });
    var toolbar = el("div", { class: "toolbar" }, [views, search, matchNav, jumpTop]);
    left.appendChild(toolbar);

    var linesBody = el("div", { id: "lines", class: "body" });
    var textBody = el("div", { id: "text", class: "body hidden" });
    var para = null;
    // A heading and a sub-heading both set `c.h`, so both open a new paragraph in the
    // full-text view.
    function headingEl(c) {
      return c.hl === 3
        ? el("h3", { class: "heading subheading", text: c.h })
        : el("h2", { class: "heading", text: c.h });
    }
    cues.forEach(function (c, i) {
      if (c.h) { linesBody.appendChild(headingEl(c)); }
      var a = el("a", { class: "ts", href: data.video + "#t=" + c.s, text: clock(c.s) });
      var txt = el("span", { class: "txt", text: c.t });
      var row = el("div", { class: "cue", "data-i": i, "data-s": c.s }, [a, txt]);
      linesBody.appendChild(row);
      lineEls.push({ row: row, txt: txt, text: c.t });

      var newPara = i === 0 || c.h || c.p || (c.s - cues[i - 1].e > GAP);
      if (c.h) textBody.appendChild(headingEl(c));
      if (newPara || !para) { para = el("p", { class: "para" }); textBody.appendChild(para); }
      var seg = el("span", { class: "seg", "data-i": i, "data-s": c.s, text: c.t + " " });
      para.appendChild(seg);
      textEls.push({ seg: seg, text: c.t + " " });
    });
    left.appendChild(linesBody);
    left.appendChild(textBody);
    var jumpBottom = el("button", { type: "button", class: "jump jump-bottom", text: "Jump to playing" });
    left.appendChild(jumpBottom);

    var player = buildPlayer([["J", "Jump to playing"], ["Enter / \\u21e7Enter", "Next / previous match"]]);
    var right = player.right;
    toolbar.appendChild(player.helpBtn);
    toolbar.appendChild(player.helpPanel);
    var jumpPlayer = el("button", { type: "button", class: "jump", text: "Jump to playing" });
    player.controls.appendChild(jumpPlayer);
    mountPanes(left, right);
    currentVideo = data.video;
    videoEl.src = data.video; // load the first frame so the player is not empty

    // The same jump-to-playing control appears in the toolbar, the player row, and the foot of
    // the transcript; all share the follow state and re-couple on a click.
    var jumps = [jumpTop, jumpPlayer, jumpBottom];
    function follow(on) { following = on; jumps.forEach(function (b) { b.classList.toggle("off", !on); }); }
    // The one jump-to-playing behavior, shared by the three buttons, the `j` key, and a line
    // click: re-couple the transcript to playback and center the playing cue.
    function jumpToPlaying() { follow(true); if (activeIdx >= 0) scrollToActive(); }
    player.keyHooks.jump = jumpToPlaying;

    function activeEl(i) { return view === "lines" ? (lineEls[i] && lineEls[i].row) : (textEls[i] && textEls[i].seg); }

    function setActive(i, scroll) {
      if (i === activeIdx) { if (scroll) scrollToActive(); return; }
      if (activeIdx >= 0) {
        if (lineEls[activeIdx]) lineEls[activeIdx].row.classList.remove("active");
        if (textEls[activeIdx]) textEls[activeIdx].seg.classList.remove("active");
      }
      activeIdx = i;
      if (i >= 0) {
        if (lineEls[i]) lineEls[i].row.classList.add("active");
        if (textEls[i]) textEls[i].seg.classList.add("active");
        if (scroll) scrollToActive();
      }
    }
    // Center the playing line vertically; at the start, with too little above it to center,
    // the browser scrolls only to the top.
    function scrollToActive() {
      var target = activeEl(activeIdx);
      if (target) target.scrollIntoView({ block: "center" });
    }
    function indexAt(t) { // the latest cue that has started at time t
      var lo = 0, hi = cues.length - 1, res = -1;
      while (lo <= hi) { var mid = (lo + hi) >> 1; if (cues[mid].s <= t) { res = mid; lo = mid + 1; } else hi = mid - 1; }
      return res;
    }

    function setView(v) {
      view = v;
      linesBody.classList.toggle("hidden", v !== "lines");
      textBody.classList.toggle("hidden", v !== "text");
      btnLines.classList.toggle("active", v === "lines");
      btnText.classList.toggle("active", v === "text");
      // Keep centred whatever the reader is on: the stepped match while decoupled, else the cue.
      if (!following && currentIdx >= 0) scrollToCursor(); else if (activeIdx >= 0) scrollToActive();
    }
    btnLines.addEventListener("click", function () { setView("lines"); });
    btnText.addEventListener("click", function () { setView("text"); });
    setView("lines");

    left.addEventListener("click", function (e) {
      var anchor = e.target.closest("a.ts");
      if (anchor && (e.metaKey || e.ctrlKey || e.shiftKey || e.altKey)) return; // open the video in a new tab
      var node = e.target.closest("[data-s]");
      if (!node) return;
      e.preventDefault();
      play(data.video, parseFloat(node.dataset.s));
      setActive(parseInt(node.dataset.i, 10), false);
      follow(true); // a chosen line is already in view, so resume following from there
    });

    // Decouple the transcript from playback on a manual scroll (wheel or touch), and re-couple
    // it from any jump button. A ctrl+wheel is a zoom, not a scroll, so it leaves following on.
    jumps.forEach(function (b) { b.addEventListener("click", jumpToPlaying); });
    left.addEventListener("wheel", function (e) { if (!e.ctrlKey && following) follow(false); });
    left.addEventListener("touchmove", function () { if (following) follow(false); });

    // Remembered playback position, best-effort: localStorage may be absent, full, or disabled
    // (Safari private mode, or a file:// page where the browser blocks storage), so every access
    // is guarded and a failure just means the position is not remembered. The key carries the
    // page's own path because every file:// page shares one storage origin, so two recordings
    // opened from disk must not overwrite each other's position.
    var POS_KEY = "lecture-pos:" + location.pathname + "|" + data.video, lastSaved = 0;
    // `resumeOffer` is the position the resume chip is currently offering (0 when none is shown):
    // while it stands, a save must not overwrite it (see worthRemembering), so briefly replaying
    // the start with the chip still up does not discard the offered position.
    var resumeOffer = 0;
    function savePos(t) { try { localStorage.setItem(POS_KEY, String(Math.floor(t))); } catch (err) {} }
    function loadPos() { try { var v = localStorage.getItem(POS_KEY); return v == null ? null : parseFloat(v); } catch (err) { return null; } }
    function clearPos() { try { localStorage.removeItem(POS_KEY); } catch (err) {} }
    // Save on the way out, so a close between throttled writes is not lost; a finished recording
    // is cleared by `ended` below, and worthRemembering keeps a close from re-saving its end.
    function rememberPos() { if (worthRemembering(videoEl.ended, videoEl.currentTime, resumeOffer)) savePos(videoEl.currentTime); }

    videoEl.addEventListener("timeupdate", function () {
      var t = videoEl.currentTime;
      setActive(indexAt(t), following);
      if (resumeOffer && t > resumeOffer) resumeOffer = 0; // played past the offer: it is stale now
      // Throttle: at most one write per SAVE_THROTTLE_S of playback.
      if (worthRemembering(videoEl.ended, t, resumeOffer) && Math.abs(t - lastSaved) >= SAVE_THROTTLE_S) { lastSaved = t; savePos(t); }
    });
    window.addEventListener("pagehide", rememberPos);
    document.addEventListener("visibilitychange", function () { if (document.hidden) rememberPos(); });
    videoEl.addEventListener("ended", clearPos);

    // Search. Only the cues whose highlight changes are rewritten each keystroke (the ones that
    // stopped matching are cleared, the current matches are re-marked), so a long transcript is
    // not fully rebuilt on every character. `matches` is the matching cue indices in order and
    // `cursor` is the one the ‹/› buttons and Enter step through (its match carries `.current`).
    var matches = [], cursor = -1, currentIdx = -1, lastQuery = null;
    function clearMark(i) {
      lineEls[i].txt.textContent = cues[i].t;
      textEls[i].seg.textContent = cues[i].t + " ";
      lineEls[i].row.classList.remove("match");
    }
    function setCurrent(i) { // the single cursor highlight, moved across both views
      if (currentIdx === i) return;
      if (currentIdx >= 0) {
        if (lineEls[currentIdx]) lineEls[currentIdx].row.classList.remove("current");
        if (textEls[currentIdx]) textEls[currentIdx].seg.classList.remove("current");
      }
      currentIdx = i;
      if (i >= 0) {
        if (lineEls[i]) lineEls[i].row.classList.add("current");
        if (textEls[i]) textEls[i].seg.classList.add("current");
      }
    }
    function updateCount() {
      count.textContent = !lastQuery ? "" : matches.length ? (cursor + 1) + " / " + matches.length : "no matches";
      prevBtn.disabled = nextBtn.disabled = !matches.length;
    }
    // Scroll the current cursor match into the middle of the pane, in whichever view is shown.
    function scrollToCursor() {
      if (currentIdx < 0) return;
      var t = activeEl(currentIdx);
      if (t) t.scrollIntoView({ block: "center" });
    }
    function revealCursor() { // show the cursor's match: move the highlight and scroll it in
      updateCount();
      setCurrent(cursor >= 0 ? matches[cursor] : -1);
      if (cursor < 0) return;
      // Reading a match decouples play-follow (as a manual scroll does), so the next timeupdate
      // does not snap the view back to the playing cue; a jump button or line click re-couples.
      follow(false);
      scrollToCursor();
    }
    function step(delta) { // move the cursor, wrapping at the ends
      if (!matches.length) return;
      cursor = stepIndex(cursor, delta, matches.length);
      revealCursor();
    }
    function runSearch(q) {
      if (q === lastQuery) return;
      lastQuery = q;
      var terms = queryTerms(q);
      var next = [], nextRanges = [];
      if (terms.length) cues.forEach(function (c, i) {
        var r = searchRanges(tokens[i], terms);
        if (r) { next.push(i); nextRanges.push(r); }
      });
      matches.forEach(function (i) { if (next.indexOf(i) < 0) clearMark(i); });
      next.forEach(function (i, k) {
        markRanges(lineEls[i].txt, cues[i].t, nextRanges[k]);
        markRanges(textEls[i].seg, cues[i].t + " ", nextRanges[k]);
        lineEls[i].row.classList.add("match");
      });
      matches = next;
      cursor = matches.length ? 0 : -1;
      revealCursor();
    }
    search.addEventListener("input", function () { runSearch(search.value.trim()); });
    // Enter steps to the next match, Shift+Enter to the previous; the ‹/› buttons do the same.
    search.addEventListener("keydown", function (e) {
      if (e.key !== "Enter" || !matches.length) return;
      e.preventDefault();
      step(e.shiftKey ? -1 : 1);
    });
    prevBtn.addEventListener("click", function () { step(-1); });
    nextBtn.addEventListener("click", function () { step(1); });
    updateCount(); // disable the nav until a search has matches

    // The dismissable "Resume at 12:34" bar, shown under the video when a remembered position is
    // worth offering. Resume plays from there and clears the bar; the x just closes it.
    function showResumeChip(t) {
      resumeOffer = t; // stands until the chip is acted on, dismissed, or played past (see above)
      var go = el("button", { type: "button", class: "go", text: "Resume" });
      var x = el("button", { type: "button", class: "x", text: "\\u00d7", "aria-label": "Dismiss" });
      var chip = el("div", { class: "resume" }, [el("span", { text: "Resume at " + clock(t) }), go, x]);
      function close() { resumeOffer = 0; if (chip.parentNode) chip.parentNode.removeChild(chip); }
      // Resume seeks there and re-couples play-follow (like a line click), then clears the offer.
      go.addEventListener("click", function () { play(data.video, t); setActive(indexAt(t), true); follow(true); close(); });
      x.addEventListener("click", close);
      right.insertBefore(chip, videoEl.nextSibling); // directly under the video
    }

    // Open at a "#t=<seconds>" fragment (e.g. the overview's "open page" link) if present. An
    // explicit deep-link wins over a remembered position; otherwise offer to resume.
    var opened = hashSeconds();
    if (opened != null) { play(data.video, opened); setActive(indexAt(opened), true); }
    else { var saved = loadPos(); if (saved != null && saved > MIN_RESUME_S) showResumeChip(saved); }
  }

  function buildCollectionPage() {
    document.title = data.title;
    var left = el("main", { id: "left", class: "pane" });
    left.appendChild(el("h1", { text: data.title }));
    var search = el("input", { id: "search", type: "search", placeholder: "Search all videos" });
    blurOnEscape(search);
    var count = el("span", { class: "count", "aria-live": "polite" }); // a screen reader announces the match count / "k / n"
    var toolbar = el("div", { class: "toolbar" }, [search, count]);
    left.appendChild(toolbar);
    var results = el("div", { id: "results", class: "body" });
    left.appendChild(results);
    // Each recording's cues tokenized once, so a keystroke across the whole folder only re-matches.
    data.videos.forEach(function (v) { v.tok = v.cues.map(function (c) { return tokenize(c.t); }); });

    var player = buildPlayer();
    var right = player.right;
    toolbar.appendChild(player.helpBtn);
    toolbar.appendChild(player.helpPanel);
    // The overview keeps a status line: its one shared player plays any recording, so it names
    // the recording a pick started (a search hit also shows the time).
    var now = el("div", { class: "now", text: "Search, or pick a recording" });
    right.appendChild(now);
    mountPanes(left, right);

    function showList() {
      results.textContent = "";
      data.videos.forEach(function (v) {
        var playBtn = el("button", { type: "button", class: "linklike", text: v.title });
        playBtn.addEventListener("click", function () { play(v.video, 0); now.textContent = v.title; });
        var open = el("a", { class: "open", href: v.page, text: "open page" });
        results.appendChild(el("div", { class: "vid" }, [playBtn, open]));
      });
    }
    function showResults(q) {
      results.textContent = "";
      var terms = queryTerms(q);
      var total = 0;
      data.videos.forEach(function (v) {
        var rows = [];
        v.cues.forEach(function (c, ci) {
          var ranges = searchRanges(v.tok[ci], terms);
          if (!ranges) return;
          total++;
          var ts = el("a", { class: "ts", href: v.video + "#t=" + c.s, text: clock(c.s) });
          var snip = el("span", { class: "snip" });
          markRanges(snip, c.t, ranges);
          var open = el("a", { class: "open", href: v.page + "#t=" + c.s, text: "page" });
          open.addEventListener("click", function (e) { e.stopPropagation(); });
          var row = el("div", { class: "result" }, [ts, snip, open]);
          row.addEventListener("click", function (e) {
            if (e.target.closest("a.ts") && (e.metaKey || e.ctrlKey || e.shiftKey || e.altKey)) return;
            if (e.target.closest("a.open")) return;
            e.preventDefault();
            play(v.video, c.s);
            now.textContent = v.title + " \\u00b7 " + clock(c.s);
          });
          rows.push(row);
        });
        if (!rows.length) return;
        results.appendChild(el("div", { class: "group" },
          [el("div", { class: "group-title", text: v.title })].concat(rows)));
      });
      count.textContent = total ? total + (total === 1 ? " match" : " matches") : "no matches";
    }
    search.addEventListener("input", function () {
      var q = search.value.trim();
      count.textContent = "";
      if (q) showResults(q); else showList();
    });
    showList();
  }

  if (data.kind === "collection") buildCollectionPage(); else buildVideoPage();
})();
"""
