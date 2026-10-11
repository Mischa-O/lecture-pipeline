# 2026-10 — Rendering a safe viewer for an untrusted transcript opened from file://

**Who:** Claude Code, directed by Mischa-O; several of these were caught by a security review
of the change.
**Tried:** the first viewer loaded the `.vtt` at runtime (via `fetch`/`<track>`), linked the
video with `encodeURI`, parsed WebVTT by the first keyword of each block, and seeked the
player as soon as a `#t=` deep-link was read.
**Believed:** a page opened from disk could fetch its sibling transcript, and standard URL
encoding plus keyword-first parsing were enough.
**Realized:** the viewer opens from `file://` over an untrusted transcript and an untrusted
video filename (the media and any hand-made `.vtt` are untrusted, per SPEC "Safety"), and
each assumption broke:
- **Browsers block `fetch`/`<track>` of a `.vtt` from `file://`.** The transcript cannot be
  loaded at runtime, so it is inlined as JSON in the page. A `</script>` inside the
  transcript text would end the data block early, so `<` in the JSON is escaped to `<`.
  Untrusted text reaches the DOM only through `textContent`, never as HTML.
- **`encodeURI` does not escape `:` `(` `)`,** so a file named `javascript:alert(1).mp4`
  became a working XSS link. Every video and page reference is neutralized with
  `_relative_url` instead: a `./` prefix plus per-segment `urllib.parse.quote`. The `./`
  prefix also defeats a protocol-relative `//host` name.
- **Classify a WebVTT block as a cue by whether it contains a `-->` line,** not by the first
  line's keyword. The skill emits a `NOTE` glued to a cue with no blank line between;
  keyword-first parsing let the `NOTE` swallow the cue, and mistook a cue id like `NOTEBOOK1`
  for a `NOTE`. `read_vtt` now checks each block for a timing line, and `_is_note` matches
  `NOTE` only as a whole token.
- **Reject a non-finite timestamp in `_parse_timestamp`.** `float("inf")`/`float("nan")`
  parse, then serialize to JSON a browser cannot parse, blanking the whole page.
- **A `#t=<seconds>` deep-link needs a `readyState < 1` guard in `play()`.** Seeking before
  `loadedmetadata` is silently ignored, so a deep-linked page opened at 0.

**Lesson → rule `viewer-neutralizes-untrusted-input`.** The viewer is the one part that
renders untrusted transcript text and filenames into a document a browser runs, with no
server and no runtime fetch between it and the data. Both injection vectors (markup in the
text, a scheme in a filename) must be closed at render time, and the parse/serialize path
must tolerate a malformed or hostile `.vtt` without losing the rest or blanking the page.

**Rejected approach:** building the full-text view by aligning the skill's `clip.md` prose
back to cue times. The edited `clip.md` prose carries no timestamps, so there is no reliable
anchor to align it back to the cues. Both views derive from the time-anchored cleaned VTT cues
instead (paragraphs from timing gaps, headings from `NOTE` markers); `clip.md` stays a
separate readable export.

**How it is proven:** the inlined JavaScript is checked with `node --check` plus real page
generation, not a DOM test harness — matching the repo convention that the browser and
transcription layers are proven on a real run, not mocked. A pytest that skips when `node` is
absent guards the script's syntax.

**Touches:** part `viewer`, part `output` (`read_vtt`, `_parse_timestamp`, `_is_note`), rule
`viewer-neutralizes-untrusted-input` (new), `tests/test_viewer.py`, `tests/test_vtt.py`.
