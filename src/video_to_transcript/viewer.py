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
    """The cues as the page's script reads them: start (`s`), end (`e`), text (`t`), and the
    section heading (`h`) on the cue that begins a section. End drives play-follow and the
    gap that breaks paragraphs in the full-text view."""
    heading_at = {heading.start: heading.text for heading in document.headings}
    cues: list[dict[str, object]] = []
    for cue in document.cues:
        item: dict[str, object] = {
            "s": round(cue.start, _CUE_TIME_DECIMALS),
            "e": round(cue.end, _CUE_TIME_DECIMALS),
            "t": cue.text,
        }
        if cue.start in heading_at:
            item["h"] = heading_at[cue.start]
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
#app { display: grid; grid-template-columns: minmax(320px, 1fr) minmax(400px, 1.3fr); height: 100vh; }

.pane { height: 100vh; overflow-y: auto; }
#left { padding: 24px 24px 64px; border-right: 1px solid var(--border); }
#left h1 { font-size: 24px; margin: 0 0 16px; }

.toolbar { display: flex; flex-wrap: wrap; gap: 10px; align-items: center;
  position: sticky; top: 0; background: var(--bg); padding: 8px 0 12px; border-bottom: 1px solid var(--border);
  margin-bottom: 16px; z-index: 1; }
.views { display: inline-flex; border: 1px solid var(--border); border-radius: 8px; overflow: hidden; }
.views button { border: 0; background: var(--card); color: var(--text); padding: 6px 12px; font: inherit; cursor: pointer; }
.views button.active { background: var(--accent); color: #fff; }
input[type="search"] { flex: 1; min-width: 140px; padding: 7px 10px; font: inherit;
  color: var(--text); background: var(--card); border: 1px solid var(--border); border-radius: 8px; }
.count { color: var(--muted); font-size: 13px; white-space: nowrap; }

.body.hidden { display: none; }
.heading { font-size: 18px; margin: 28px 0 8px; padding-bottom: 6px; border-bottom: 1px solid var(--border); }
.heading:first-child { margin-top: 0; }

.cue { display: flex; gap: 10px; padding: 3px 6px; border-radius: 6px; cursor: pointer; align-items: baseline; }
.cue:hover { background: var(--accent-bg); }
.cue.active { background: var(--accent-bg); box-shadow: inset 3px 0 0 var(--accent); }
a.ts { flex: none; font-variant-numeric: tabular-nums; font-weight: 600; font-size: 0.85em;
  color: var(--accent); background: var(--accent-bg); text-decoration: none; padding: 0 7px; border-radius: 6px; }
a.ts:hover { text-decoration: underline; }
.cue .txt { flex: 1; }

#text { font-size: 17px; }
#text .para { margin: 0 0 14px; }
.seg { cursor: pointer; border-radius: 3px; }
.seg:hover { background: var(--accent-bg); }
.seg.active { background: var(--accent-bg); box-shadow: inset 0 -2px 0 var(--accent); }
.cue.match, .result { scroll-margin: 80px; }
mark { background: var(--mark); color: var(--mark-text); border-radius: 3px; }

.player { padding: 20px; display: flex; flex-direction: column; gap: 10px; }
video { width: 100%; max-height: calc(100vh - 80px); background: #000; border-radius: 10px; }
.now { color: var(--muted); font-size: 14px; min-height: 1.4em; font-variant-numeric: tabular-nums; }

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
  #left { border-right: 0; }
}
"""


# The page behavior. One script serves both pages and branches on the inlined data's `kind`.
# All transcript text reaches the DOM through `textContent` (never innerHTML), so untrusted
# text cannot inject markup; `mark()` builds highlight spans the same safe way.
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
      else if (k.indexOf("data-") === 0 || k === "href" || k === "type" || k === "placeholder")
        n.setAttribute(k, props[k]);
      else n[k] = props[k];
    }
    if (kids) kids.forEach(function (c) {
      n.appendChild(typeof c === "string" ? document.createTextNode(c) : c);
    });
    return n;
  }

  // Replace a node's content with `text`, wrapping each case-insensitive occurrence of
  // `query` in a <mark>. Builds text nodes and <mark> elements, so the text is never HTML.
  function mark(node, text, query) {
    node.textContent = "";
    if (!query) { node.appendChild(document.createTextNode(text)); return; }
    var lower = text.toLowerCase(), q = query.toLowerCase(), i = 0, j;
    while ((j = lower.indexOf(q, i)) >= 0) {
      if (j > i) node.appendChild(document.createTextNode(text.slice(i, j)));
      var m = document.createElement("mark");
      m.textContent = text.slice(j, j + query.length);
      node.appendChild(m);
      i = j + query.length;
    }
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

  function buildVideoPage() {
    document.title = data.title || data.video;
    var cues = data.cues, lineEls = [], textEls = [], activeIdx = -1, view = "lines";

    var left = el("main", { id: "left", class: "pane" });
    left.appendChild(el("h1", { text: data.title || data.video }));

    var btnLines = el("button", { type: "button", text: "Lines", "data-view": "lines" });
    var btnText = el("button", { type: "button", text: "Full text", "data-view": "text" });
    var views = el("div", { class: "views" }, [btnLines, btnText]);
    var search = el("input", { id: "search", type: "search", placeholder: "Search transcript" });
    var count = el("span", { class: "count" });
    left.appendChild(el("div", { class: "toolbar" }, [views, search, count]));

    var linesBody = el("div", { id: "lines", class: "body" });
    var textBody = el("div", { id: "text", class: "body hidden" });
    var para = null;
    cues.forEach(function (c, i) {
      if (c.h) { linesBody.appendChild(el("h2", { class: "heading", text: c.h })); }
      var a = el("a", { class: "ts", href: data.video + "#t=" + c.s, text: clock(c.s) });
      var txt = el("span", { class: "txt", text: c.t });
      var row = el("div", { class: "cue", "data-i": i, "data-s": c.s }, [a, txt]);
      linesBody.appendChild(row);
      lineEls.push({ row: row, txt: txt, text: c.t });

      var newPara = i === 0 || c.h || (c.s - cues[i - 1].e > GAP);
      if (c.h) textBody.appendChild(el("h2", { class: "heading", text: c.h }));
      if (newPara || !para) { para = el("p", { class: "para" }); textBody.appendChild(para); }
      var seg = el("span", { class: "seg", "data-i": i, "data-s": c.s, text: c.t + " " });
      para.appendChild(seg);
      textEls.push({ seg: seg, text: c.t + " " });
    });
    left.appendChild(linesBody);
    left.appendChild(textBody);

    var right = el("aside", { class: "pane player" });
    videoEl = el("video", { controls: true, preload: "metadata" });
    var now = el("div", { class: "now", text: "Click any line to play from there" });
    right.appendChild(videoEl);
    right.appendChild(now);

    app.appendChild(left);
    app.appendChild(right);
    currentVideo = data.video;
    videoEl.src = data.video; // load the first frame so the player is not empty

    function visibleBody() { return view === "lines" ? linesBody : textBody; }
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
        now.textContent = clock(cues[i].s);
        if (scroll) scrollToActive();
      }
    }
    function scrollToActive() {
      var target = activeEl(activeIdx);
      if (target) target.scrollIntoView({ block: "nearest" });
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
      if (activeIdx >= 0) scrollToActive();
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
    });

    videoEl.addEventListener("timeupdate", function () { setActive(indexAt(videoEl.currentTime), true); });

    // Search. Only the cues whose highlight changes are rewritten each keystroke (the ones
    // that stopped matching are cleared, the current matches are re-marked), so a long
    // transcript is not fully rebuilt on every character.
    var matches = [], lastQuery = null;
    function clearMark(i) {
      lineEls[i].txt.textContent = cues[i].t;
      textEls[i].seg.textContent = cues[i].t + " ";
      lineEls[i].row.classList.remove("match");
    }
    function runSearch(q) {
      if (q === lastQuery) return;
      lastQuery = q;
      var ql = q.toLowerCase();
      var next = [];
      if (q) cues.forEach(function (c, i) { if (c.t.toLowerCase().indexOf(ql) >= 0) next.push(i); });
      matches.forEach(function (i) { if (next.indexOf(i) < 0) clearMark(i); });
      next.forEach(function (i) {
        mark(lineEls[i].txt, cues[i].t, q);
        mark(textEls[i].seg, cues[i].t + " ", q);
        lineEls[i].row.classList.add("match");
      });
      matches = next;
      count.textContent = !q ? "" : matches.length ? matches.length + (matches.length === 1 ? " match" : " matches") : "no matches";
      if (matches.length) { var t = activeEl(matches[0]); if (t) t.scrollIntoView({ block: "center" }); }
    }
    search.addEventListener("input", function () { runSearch(search.value.trim()); });
    search.addEventListener("keydown", function (e) {
      if (e.key !== "Enter" || !matches.length) return;
      e.preventDefault();
      var next = matches.find(function (i) { return i > activeIdx; });
      var i = next != null ? next : matches[0];
      setActive(i, true);
    });

    // Open at a "#t=<seconds>" fragment (e.g. the overview's "open page" link) if present.
    var opened = hashSeconds();
    if (opened != null) { play(data.video, opened); setActive(indexAt(opened), true); }
  }

  function buildCollectionPage() {
    document.title = data.title;
    var left = el("main", { id: "left", class: "pane" });
    left.appendChild(el("h1", { text: data.title }));
    var search = el("input", { id: "search", type: "search", placeholder: "Search all videos" });
    var count = el("span", { class: "count" });
    left.appendChild(el("div", { class: "toolbar" }, [search, count]));
    var results = el("div", { id: "results", class: "body" });
    left.appendChild(results);

    var right = el("aside", { class: "pane player" });
    videoEl = el("video", { controls: true, preload: "metadata" });
    var now = el("div", { class: "now", text: "Search, or pick a recording" });
    right.appendChild(videoEl);
    right.appendChild(now);
    app.appendChild(left);
    app.appendChild(right);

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
      var total = 0;
      data.videos.forEach(function (v) {
        var hits = v.cues.filter(function (c) { return c.t.toLowerCase().indexOf(q.toLowerCase()) >= 0; });
        if (!hits.length) return;
        var group = el("div", { class: "group" }, [el("div", { class: "group-title", text: v.title })]);
        hits.forEach(function (c) {
          total++;
          var ts = el("a", { class: "ts", href: v.video + "#t=" + c.s, text: clock(c.s) });
          var snip = el("span", { class: "snip" });
          mark(snip, c.t, q);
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
          group.appendChild(row);
        });
        results.appendChild(group);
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
