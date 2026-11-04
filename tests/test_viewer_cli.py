"""The transcript-viewer command: which pages it builds, what it skips, the overview it
rebuilds, and the failures it reports as one plain line."""

import json

from video_to_transcript import viewer_cli

VTT = "WEBVTT\n\n00:00:00.000 --> 00:00:01.000\nhello\n"


def media_with_vtt(directory, stem, suffix=".vtt"):
    directory.mkdir(parents=True, exist_ok=True)
    (directory / f"{stem}.mp4").write_bytes(b"")
    (directory / f"{stem}{suffix}").write_text(VTT, encoding="utf-8")


def overview_data(path):
    marker = '<script type="application/json" id="data">'
    text = path.read_text(encoding="utf-8")
    start = text.index(marker) + len(marker)
    end = text.index("</script>", start)
    return json.loads(text[start:end].replace("\\u003c", "<"))


def test_builds_a_page_for_a_single_file(tmp_path, capsys):
    media_with_vtt(tmp_path, "clip")
    assert viewer_cli.main([str(tmp_path / "clip.mp4")]) == 0
    page = tmp_path / "clip.html"
    assert page.exists()
    assert 'id="data"' in page.read_text(encoding="utf-8")
    assert "built clip.html" in capsys.readouterr().out


def test_single_file_without_a_transcript_fails(tmp_path, capsys):
    (tmp_path / "clip.mp4").write_bytes(b"")
    assert viewer_cli.main([str(tmp_path / "clip.mp4")]) == 1
    out = capsys.readouterr()
    assert "no transcript yet" in out.err
    assert "no transcript yet" not in out.out  # reported once, on stderr, not also on stdout


def test_a_non_utf8_transcript_is_reported_not_a_traceback(tmp_path, capsys):
    # An untrusted/hand-made .vtt that is not valid UTF-8 must fail with one plain line and a
    # non-zero exit, never a raw UnicodeDecodeError traceback.
    (tmp_path / "clip.mp4").write_bytes(b"")
    (tmp_path / "clip.vtt").write_bytes(b"WEBVTT\n\n00:00:00.000 --> 00:00:01.000\nca\xe9 va\n")
    assert viewer_cli.main([str(tmp_path / "clip.mp4")]) == 1
    assert "clip.mp4: failed" in capsys.readouterr().err
    assert not (tmp_path / "clip.html").exists()


def test_one_unreadable_transcript_does_not_abort_a_folder(tmp_path, capsys):
    media_with_vtt(tmp_path, "good")
    (tmp_path / "bad.mp4").write_bytes(b"")
    (tmp_path / "bad.vtt").write_bytes(b"\xff\xfe not utf-8")
    assert viewer_cli.main([str(tmp_path)]) == 1  # the run reports a failure
    assert (tmp_path / "good.html").exists()  # but the good recording was still built
    assert "bad.mp4: failed" in capsys.readouterr().err


def test_folder_builds_each_page_and_one_overview(tmp_path, capsys):
    media_with_vtt(tmp_path, "a")
    media_with_vtt(tmp_path / "sub", "b")
    assert viewer_cli.main([str(tmp_path), "--title", "Course"]) == 0
    assert (tmp_path / "a.html").exists()
    assert (tmp_path / "sub" / "b.html").exists()
    overview = tmp_path / "index.html"
    assert overview.exists()

    data = overview_data(overview)
    assert data["kind"] == "collection"
    assert data["title"] == "Course"
    assert sorted(v["video"] for v in data["videos"]) == ["./a.mp4", "./sub/b.mp4"]
    assert sorted(v["page"] for v in data["videos"]) == ["./a.html", "./sub/b.html"]  # forward slashes
    assert "built overview of 2 recordings" in capsys.readouterr().out


def test_overview_is_rebuilt_when_a_new_recording_arrives(tmp_path):
    media_with_vtt(tmp_path, "a")
    viewer_cli.main([str(tmp_path)])
    assert len(overview_data(tmp_path / "index.html")["videos"]) == 1
    # A new recording drops in; re-running adds it to the overview without --force.
    media_with_vtt(tmp_path, "b")
    viewer_cli.main([str(tmp_path)])
    assert len(overview_data(tmp_path / "index.html")["videos"]) == 2


def test_skips_an_existing_page_then_force_rebuilds_it(tmp_path, capsys):
    media_with_vtt(tmp_path, "clip")
    viewer_cli.main([str(tmp_path / "clip.mp4")])
    (tmp_path / "clip.html").write_text("STALE", encoding="utf-8")
    capsys.readouterr()

    viewer_cli.main([str(tmp_path / "clip.mp4")])
    assert (tmp_path / "clip.html").read_text(encoding="utf-8") == "STALE"
    assert "skipped" in capsys.readouterr().out

    viewer_cli.main([str(tmp_path / "clip.mp4"), "--force"])
    assert (tmp_path / "clip.html").read_text(encoding="utf-8") != "STALE"
    assert "built clip.html" in capsys.readouterr().out


def test_skipped_page_still_counts_in_a_rebuilt_overview(tmp_path):
    # A page skipped as already-built is still listed on the overview, so the overview is
    # complete even on a re-run that rebuilds nothing.
    media_with_vtt(tmp_path, "a")
    viewer_cli.main([str(tmp_path)])
    (tmp_path / "index.html").unlink()
    viewer_cli.main([str(tmp_path)])  # a.html exists and is skipped; the overview is remade
    assert len(overview_data(tmp_path / "index.html")["videos"]) == 1


def test_clean_vtt_is_preferred_over_the_raw_vtt(tmp_path):
    media_with_vtt(tmp_path, "clip")
    (tmp_path / "clip.clean.vtt").write_text(
        "WEBVTT\n\nNOTE title: Corrected\n\n00:00:00.000 --> 00:00:01.000\nhello world\n",
        encoding="utf-8",
    )
    viewer_cli.main([str(tmp_path / "clip.mp4")])
    marker = '<script type="application/json" id="data">'
    page = (tmp_path / "clip.html").read_text(encoding="utf-8")
    payload = page[page.index(marker) + len(marker) : page.index("</script>", page.index(marker))]
    data = json.loads(payload.replace("\\u003c", "<"))
    assert data["title"] == "clip: Corrected"  # the stem, then the cleaned NOTE title
    assert data["cues"][0]["t"] == "hello world"


def test_folder_title_names_the_overview_not_each_recording(tmp_path):
    # --title in a folder is the overview heading; each recording keeps its own title.
    media_with_vtt(tmp_path, "a")
    (tmp_path / "a.clean.vtt").write_text(
        "WEBVTT\n\nNOTE title: A's Own Title\n\n00:00:00.000 --> 00:00:01.000\nhi\n",
        encoding="utf-8",
    )
    media_with_vtt(tmp_path, "b")  # a raw .vtt with no title
    viewer_cli.main([str(tmp_path), "--title", "Course"])
    assert overview_data(tmp_path / "index.html")["title"] == "Course"
    assert overview_data(tmp_path / "a.html")["title"] == "a: A's Own Title"  # stem + its own title
    assert overview_data(tmp_path / "b.html")["title"] == "b"  # its stem alone, not "Course"


def test_page_and_entry_titles_prefix_the_filename_stem(tmp_path):
    # A recording's page and its overview entry name both the file and its subject, as
    # "<stem>: <NOTE title>"; a recording with no cleaned title shows its stem alone.
    media_with_vtt(tmp_path, "Lecture05")
    (tmp_path / "Lecture05.clean.vtt").write_text(
        "WEBVTT\n\nNOTE title: ARM CCA and Confidential Accelerators\n\n"
        "00:00:00.000 --> 00:00:01.000\nhi\n",
        encoding="utf-8",
    )
    media_with_vtt(tmp_path, "plain")  # a raw .vtt, no title
    viewer_cli.main([str(tmp_path)])
    assert overview_data(tmp_path / "Lecture05.html")["title"] == "Lecture05: ARM CCA and Confidential Accelerators"
    entries = {v["title"] for v in overview_data(tmp_path / "index.html")["videos"]}
    assert "Lecture05: ARM CCA and Confidential Accelerators" in entries
    assert "plain" in entries


def test_single_file_title_override_is_used_verbatim(tmp_path):
    # --title on a single file is the heading verbatim, with no stem prefix: an explicit
    # override, not the derived "<stem>: <title>".
    media_with_vtt(tmp_path, "clip")
    (tmp_path / "clip.clean.vtt").write_text(
        "WEBVTT\n\nNOTE title: Auto Title\n\n00:00:00.000 --> 00:00:01.000\nhi\n",
        encoding="utf-8",
    )
    viewer_cli.main([str(tmp_path / "clip.mp4"), "--title", "My Own Heading"])
    assert overview_data(tmp_path / "clip.html")["title"] == "My Own Heading"


def test_a_recording_whose_page_fails_to_write_is_left_off_the_overview(tmp_path):
    # If a page cannot be written, the recording must not be listed on the overview (which
    # would be a link to a file that was never written).
    media_with_vtt(tmp_path, "good")
    media_with_vtt(tmp_path, "bad")
    (tmp_path / "outside.html").write_text("x", encoding="utf-8")
    (tmp_path / "bad.html").symlink_to(tmp_path / "outside.html")  # write_viewer refuses this
    assert viewer_cli.main([str(tmp_path), "--force"]) == 1
    titles = [v["title"] for v in overview_data(tmp_path / "index.html")["videos"]]
    assert "good" in titles
    assert "bad" not in titles


def test_folder_where_every_transcript_fails_reports_the_failures(tmp_path, capsys):
    # Transcripts that exist but cannot be read are a failure, not "no transcripts found".
    for stem in ("a", "b"):
        (tmp_path / f"{stem}.mp4").write_bytes(b"")
        (tmp_path / f"{stem}.vtt").write_bytes(b"\xff\xfe not utf-8")
    assert viewer_cli.main([str(tmp_path)]) == 1
    err = capsys.readouterr().err
    assert "could not be built" in err
    assert "no transcripts found" not in err


def test_missing_path_reports_and_exits_nonzero(tmp_path, capsys):
    assert viewer_cli.main([str(tmp_path / "nope.mp4")]) == 1
    assert "no such file" in capsys.readouterr().err


def test_folder_with_no_media_reports_and_exits_nonzero(tmp_path, capsys):
    (tmp_path / "notes.txt").write_text("x", encoding="utf-8")
    assert viewer_cli.main([str(tmp_path)]) == 1
    assert "no audio or video files found" in capsys.readouterr().err


def test_folder_with_media_but_no_transcripts_reports_and_exits_nonzero(tmp_path, capsys):
    (tmp_path / "clip.mp4").write_bytes(b"")
    assert viewer_cli.main([str(tmp_path)]) == 1
    assert "no transcripts found" in capsys.readouterr().err


def test_stem_collision_reports_and_exits_nonzero(tmp_path, capsys):
    (tmp_path / "clip.mp4").write_bytes(b"")
    (tmp_path / "clip.mov").write_bytes(b"")
    assert viewer_cli.main([str(tmp_path)]) == 1
    assert "same viewer" in capsys.readouterr().err


def test_a_recording_named_index_is_refused(tmp_path, capsys):
    media_with_vtt(tmp_path, "index")
    assert viewer_cli.main([str(tmp_path)]) == 1
    assert "overwrite the overview" in capsys.readouterr().err
