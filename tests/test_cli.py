import json

import pytest

from video_to_transcript import cli
from video_to_transcript.errors import TranscriptError
from video_to_transcript.transcript import Segment, Transcript


class FakeTranscriber:
    """Stands in for the real model so the CLI's orchestration is tested without a load."""

    def __init__(self, model: str, compute_type: str) -> None:
        self.model = model

    def transcribe(self, path, language):
        return Transcript(
            language=language,
            model=self.model,
            duration_seconds=1.0,
            segments=(Segment(0.0, 1.0, "hello"),),
        )


class FailingTranscriber(FakeTranscriber):
    """Fails on any file whose name starts with 'bad', to exercise continue-on-error."""

    def transcribe(self, path, language):
        if path.name.startswith("bad"):
            raise RuntimeError("undecodable")
        return super().transcribe(path, language)


@pytest.fixture
def fake_model(monkeypatch):
    monkeypatch.setattr(cli, "Transcriber", FakeTranscriber)


def test_one_bad_file_does_not_abort_the_batch(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(cli, "Transcriber", FailingTranscriber)
    (tmp_path / "bad.mp3").write_bytes(b"")
    (tmp_path / "good.mp3").write_bytes(b"")
    assert cli.main([str(tmp_path), "--language", "en"]) == 1  # a file failed
    assert (tmp_path / "good.json").exists()  # the good one was still processed
    assert not (tmp_path / "bad.json").exists()
    assert "bad.mp3: failed" in capsys.readouterr().err


def test_transcribes_a_directory_and_writes_outputs(tmp_path, fake_model, capsys):
    (tmp_path / "a.mp3").write_bytes(b"")
    assert cli.main([str(tmp_path), "--language", "en", "--model", "tiny"]) == 0
    assert (tmp_path / "a.json").exists()
    assert (tmp_path / "a.md").read_text(encoding="utf-8") == "hello\n"
    out = capsys.readouterr().out
    assert "transcribing" in out
    assert "done (1 segment)" in out


def test_skips_when_done_then_force_reprocesses(tmp_path, fake_model, capsys):
    (tmp_path / "a.mp3").write_bytes(b"")
    cli.main([str(tmp_path), "--language", "en"])
    capsys.readouterr()
    # A skip leaves existing output untouched.
    (tmp_path / "a.md").write_text("STALE", encoding="utf-8")
    (tmp_path / "a.json").write_text("STALE", encoding="utf-8")
    assert cli.main([str(tmp_path), "--language", "en"]) == 0
    assert "skipped" in capsys.readouterr().out
    assert (tmp_path / "a.md").read_text(encoding="utf-8") == "STALE"
    assert (tmp_path / "a.json").read_text(encoding="utf-8") == "STALE"
    # --force rewrites both files.
    assert cli.main([str(tmp_path), "--language", "en", "--force"]) == 0
    forced = capsys.readouterr().out
    assert "transcribing" in forced
    assert "skipped" not in forced
    assert (tmp_path / "a.md").read_text(encoding="utf-8") == "hello\n"
    assert json.loads((tmp_path / "a.json").read_text(encoding="utf-8"))["segments"]


def test_flags_reach_the_transcriber_and_output(tmp_path, monkeypatch, capsys):
    received = {}

    class Recording(FakeTranscriber):
        def __init__(self, model, compute_type):
            super().__init__(model, compute_type)
            received["model"] = model
            received["compute_type"] = compute_type

    monkeypatch.setattr(cli, "Transcriber", Recording)
    (tmp_path / "a.mp3").write_bytes(b"")
    cli.main([str(tmp_path), "--language", "de", "--model", "medium", "--compute-type", "float32"])
    data = json.loads((tmp_path / "a.json").read_text(encoding="utf-8"))
    assert data["language"] == "de"
    assert data["model"] == "medium"
    assert received == {"model": "medium", "compute_type": "float32"}


def test_defaults_apply_when_no_flags_given(tmp_path, fake_model):
    (tmp_path / "a.mp3").write_bytes(b"")
    cli.main([str(tmp_path)])
    data = json.loads((tmp_path / "a.json").read_text(encoding="utf-8"))
    assert data["language"] == "en"
    assert data["model"] == "small"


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
    (tmp_path / "a.json").write_text("{}", encoding="utf-8")
    (tmp_path / "a.md").write_text("x", encoding="utf-8")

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
