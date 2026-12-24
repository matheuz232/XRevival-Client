"""HTTP request framing must reject invalid or oversized content lengths."""

from launcher.window import content_length


def test_content_length_accepts_zero_and_valid_sizes():
    assert content_length("0") == 0
    assert content_length("128") == 128


def test_content_length_rejects_missing_malformed_and_negative_values():
    for value in (None, "", "abc", "-1", "1.5"):
        assert content_length(value) is None
