import io
import sys
import types

import pytest

from video_to_transcript import cli
from video_to_transcript.errors import TranscriptError
from video_to_transcript.transcript import Segment, Transcript


class FakeTranscriber:
    """Stands in for the real model so the CLI's orchestration is tested without a load."""

    def __init__(self, model: str, compute_type: str) -> None:
        self.model = model

    def transcribe(self, path, language, progress=None):
        transcript = Transcript(
            language=language,
            model=self.model,
            duration_seconds=1.0,
            segments=(Segment(0.0, 1.0, "hello"),),
        )
        if progress is not None:  # report as the real transcriber does: once per segment
            for segment in transcript.segments:
                progress(segment.end, transcript.duration_seconds)
        return transcript


class FailingTranscriber(FakeTranscriber):
    """Fails on any file whose name starts with 'bad', to exercise continue-on-error."""

    def transcribe(self, path, language, progress=None):
        if path.name.startswith("bad"):
            raise RuntimeError("undecodable")
        return super().transcribe(path, language, progress)


@pytest.fixture
def fake_model(monkeypatch):
    monkeypatch.setattr(cli, "Transcriber", FakeTranscriber)


def test_one_bad_file_does_not_abort_the_batch(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(cli, "Transcriber", FailingTranscriber)
    (tmp_path / "bad.mp3").write_bytes(b"")
    (tmp_path / "good.mp3").write_bytes(b"")
    assert cli.main([str(tmp_path), "--language", "en"]) == 1  # a file failed
    assert (tmp_path / "good.vtt").exists()  # the good one was still processed
    assert not (tmp_path / "bad.vtt").exists()
    assert "bad.mp3: failed" in capsys.readouterr().err


def test_transcribes_a_directory_and_writes_outputs(tmp_path, fake_model, capsys):
    (tmp_path / "a.mp3").write_bytes(b"")
    assert cli.main([str(tmp_path), "--language", "en", "--model", "tiny"]) == 0
    assert (tmp_path / "a.vtt").read_text(encoding="utf-8") == (
        "WEBVTT\n\n00:00:00.000 --> 00:00:01.000\nhello\n"
    )
    assert not (tmp_path / "a.json").exists()  # the tool writes only the .vtt
    assert not (tmp_path / "a.md").exists()
    out = capsys.readouterr().out
    assert "transcribing" in out
    assert "done (1 segment)" in out


def test_skips_when_done_then_force_reprocesses(tmp_path, fake_model, capsys):
    (tmp_path / "a.mp3").write_bytes(b"")
    cli.main([str(tmp_path), "--language", "en"])
    capsys.readouterr()
    # A skip leaves existing output untouched.
    (tmp_path / "a.vtt").write_text("STALE", encoding="utf-8")
    assert cli.main([str(tmp_path), "--language", "en"]) == 0
    assert "skipped" in capsys.readouterr().out
    assert (tmp_path / "a.vtt").read_text(encoding="utf-8") == "STALE"
    # --force rewrites the output.
    assert cli.main([str(tmp_path), "--language", "en", "--force"]) == 0
    forced = capsys.readouterr().out
    assert "transcribing" in forced
    assert "skipped" not in forced
    assert (tmp_path / "a.vtt").read_text(encoding="utf-8").startswith("WEBVTT\n\n")


def _recording_transcriber(received: dict):
    """A transcriber that records the model and compute type it was built with, and the
    language it was asked to transcribe. The bare VTT records none of these, so the flags
    are checked where they are used, not in the output."""

    class Recording(FakeTranscriber):
        def __init__(self, model, compute_type):
            super().__init__(model, compute_type)
            received["model"] = model
            received["compute_type"] = compute_type

        def transcribe(self, path, language, progress=None):
            received["language"] = language
            return super().transcribe(path, language, progress)

    return Recording


def test_flags_reach_the_transcriber(tmp_path, monkeypatch):
    received: dict = {}
    monkeypatch.setattr(cli, "Transcriber", _recording_transcriber(received))
    (tmp_path / "a.mp3").write_bytes(b"")
    cli.main([str(tmp_path), "--language", "de", "--model", "medium", "--compute-type", "float32"])
    assert received == {"model": "medium", "compute_type": "float32", "language": "de"}


def test_defaults_apply_when_no_flags_given(tmp_path, monkeypatch):
    received: dict = {}
    monkeypatch.setattr(cli, "Transcriber", _recording_transcriber(received))
    (tmp_path / "a.mp3").write_bytes(b"")
    cli.main([str(tmp_path)])
    assert received == {"model": "small", "compute_type": "int8", "language": "en"}


def test_stem_collision_reports_and_exits_nonzero(tmp_path, fake_model, capsys):
    (tmp_path / "clip.mp3").write_bytes(b"")
    (tmp_path / "clip.mp4").write_bytes(b"")
    assert cli.main([str(tmp_path), "--language", "en"]) == 1
    assert "same transcript" in capsys.readouterr().err


def test_invalid_language_reports_and_exits_nonzero(tmp_path, fake_model, capsys):
    (tmp_path / "a.mp3").write_bytes(b"")
    assert cli.main([str(tmp_path), "--language", "zz"]) == 1
    assert "not a language" in capsys.readouterr().err


def test_all_skipped_run_never_constructs_the_model(tmp_path, monkeypatch, capsys):
    (tmp_path / "a.mp3").write_bytes(b"")
    (tmp_path / "a.vtt").write_text("WEBVTT\n", encoding="utf-8")

    class Exploding:
        def __init__(self, *args, **kwargs):
            raise AssertionError("model was constructed on an all-skipped run")

    monkeypatch.setattr(cli, "Transcriber", Exploding)
    assert cli.main([str(tmp_path), "--language", "en"]) == 0
    assert "skipped" in capsys.readouterr().out


def test_model_load_failure_aborts_the_whole_run(tmp_path, monkeypatch, capsys):
    (tmp_path / "a.mp3").write_bytes(b"")
    (tmp_path / "b.mp3").write_bytes(b"")

    class Failing:
        def __init__(self, *args, **kwargs):
            raise TranscriptError("could not load the model 'x' (nope)")

    monkeypatch.setattr(cli, "Transcriber", Failing)
    assert cli.main([str(tmp_path), "--language", "en"]) == 1
    err = capsys.readouterr().err
    assert "could not load the model" in err
    assert "file(s) could not be transcribed" not in err  # stopped, not tallied per file


def test_missing_path_reports_and_exits_nonzero(tmp_path, capsys):
    assert cli.main([str(tmp_path / "nope.mp4")]) == 1
    assert "no such file" in capsys.readouterr().err


def test_directory_with_no_media_reports_and_exits_nonzero(tmp_path, fake_model, capsys):
    (tmp_path / "notes.txt").write_text("x", encoding="utf-8")
    assert cli.main([str(tmp_path)]) == 1
    assert "no audio or video files found" in capsys.readouterr().err


def test_progress_report_drives_a_bar_and_clamps_past_the_duration(monkeypatch):
    # On a terminal the callback advances the bar by the increment since the last call, and
    # clamps a final segment that ends past the reported duration so the bar never exceeds it.
    updates: list[object] = []
    created: list[object] = []

    class FakeBar:
        def __init__(self, **kwargs):
            self.kwargs = kwargs
            created.append(self)

        def update(self, n):
            updates.append(round(n, 4))

        def close(self):
            updates.append("closed")

    fake_tqdm = types.ModuleType("tqdm")
    fake_tqdm.tqdm = FakeBar
    monkeypatch.setitem(sys.modules, "tqdm", fake_tqdm)
    monkeypatch.setattr(cli.sys, "stderr", types.SimpleNamespace(isatty=lambda: True))

    with cli._transcription_progress() as report:
        assert report is not None
        report(1.0, 4.0)  # creates the bar, advances to 1.0
        report(2.5, 4.0)  # +1.5
        report(5.0, 4.0)  # past the 4.0 duration -> clamped to 4.0, so +1.5 not +2.5
    assert updates == [1.0, 1.5, 1.5, "closed"]
    # One bar, built once on the first call with the known-duration format and total.
    assert len(created) == 1
    assert created[0].kwargs["total"] == 4.0
    assert created[0].kwargs["bar_format"] == cli._BAR_FORMAT
    assert created[0].kwargs["unit"] == "s"
    assert created[0].kwargs["leave"] is False  # a left-behind bar would strand a line


def test_no_progress_bar_when_stderr_is_not_a_terminal(monkeypatch):
    # Redirected output gets no callback, so a bar never reaches captured output or a file.
    monkeypatch.setattr(cli.sys, "stderr", types.SimpleNamespace(isatty=lambda: False))
    with cli._transcription_progress() as report:
        assert report is None


def test_progress_bar_falls_back_to_default_format_without_a_usable_duration(monkeypatch):
    # A usable duration selects the custom format; an unusable one falls back to tqdm's
    # default (total and bar_format both None), the branch that avoids the None-total crash.
    created: list[dict] = []

    class FakeBar:
        def __init__(self, **kwargs):
            created.append(kwargs)

        def update(self, n):
            pass

        def close(self):
            pass

    fake_tqdm = types.ModuleType("tqdm")
    fake_tqdm.tqdm = FakeBar
    monkeypatch.setitem(sys.modules, "tqdm", fake_tqdm)
    monkeypatch.setattr(cli.sys, "stderr", types.SimpleNamespace(isatty=lambda: True))

    with cli._transcription_progress() as report:
        report(1.0, 0.0)  # no usable duration
    assert created[0]["total"] is None
    assert created[0]["bar_format"] is None


def test_run_builds_and_advances_the_bar_on_a_terminal(tmp_path, fake_model, monkeypatch):
    # The end-to-end wiring: on a terminal, cli.main threads the callback through
    # transcribe() so the bar is actually built and advanced (not just the helper in isolation).
    updates: list[object] = []
    created: list[dict] = []

    class FakeBar:
        def __init__(self, **kwargs):
            created.append(kwargs)

        def update(self, n):
            updates.append(round(n, 4))

        def close(self):
            updates.append("closed")

    fake_tqdm = types.ModuleType("tqdm")
    fake_tqdm.tqdm = FakeBar
    monkeypatch.setitem(sys.modules, "tqdm", fake_tqdm)
    monkeypatch.setattr(cli.sys, "stderr", types.SimpleNamespace(isatty=lambda: True))

    (tmp_path / "a.mp3").write_bytes(b"")
    assert cli.main([str(tmp_path), "--language", "en"]) == 0
    assert created, "no progress bar was built on a terminal run"
    assert any(isinstance(u, float) and u > 0 for u in updates), updates
    assert updates[-1] == "closed"


def test_progress_bar_tolerates_a_file_with_no_usable_duration(monkeypatch):
    # A zero, negative, or non-finite duration must not crash the real tqdm bar: a None total
    # once crashed the custom format. The custom format is used only for a usable duration.
    class FakeTTY(io.StringIO):
        def isatty(self):
            return True

    for duration in (10.0, 0.0, -1.0, float("inf"), float("nan")):
        monkeypatch.setattr(cli.sys, "stderr", FakeTTY())
        with cli._transcription_progress() as report:  # the real tqdm, not a fake
            report(1.0, duration)
            report(12.0, duration)  # also a value past a finite duration


def test_model_loading_notice_prints_before_the_first_file(tmp_path, fake_model, capsys):
    (tmp_path / "a.mp3").write_bytes(b"")
    cli.main([str(tmp_path), "--language", "en", "--model", "tiny"])
    assert "loading the 'tiny' model" in capsys.readouterr().out


def test_model_loads_once_and_notice_prints_once_across_files(tmp_path, monkeypatch, capsys):
    # The model is built once for a whole run, and the notice prints once, before that build.
    constructed: list[str] = []

    class CountingTranscriber(FakeTranscriber):
        def __init__(self, model, compute_type):
            super().__init__(model, compute_type)
            constructed.append(model)

    monkeypatch.setattr(cli, "Transcriber", CountingTranscriber)
    (tmp_path / "a.mp3").write_bytes(b"")
    (tmp_path / "b.mp3").write_bytes(b"")
    assert cli.main([str(tmp_path), "--language", "en"]) == 0
    out = capsys.readouterr().out
    assert constructed == ["small"]  # one model for both files, not one per file
    assert out.count("loading the") == 1
    assert out.index("loading the") < out.index("a.mp3: transcribing")  # notice comes first


def test_no_model_loading_notice_on_an_all_skipped_run(tmp_path, fake_model, capsys):
    (tmp_path / "a.mp3").write_bytes(b"")
    (tmp_path / "a.vtt").write_text("WEBVTT\n", encoding="utf-8")
    cli.main([str(tmp_path), "--language", "en"])
    assert "loading the" not in capsys.readouterr().out
