from video_to_transcript.errors import one_line


def test_one_line_collapses_whitespace():
    assert one_line("a\n  b\tc") == "a b c"


def test_one_line_falls_back_to_type_name_when_message_is_empty():
    assert one_line(ValueError("")) == "ValueError"
