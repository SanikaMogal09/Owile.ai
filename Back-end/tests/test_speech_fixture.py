"""Check synthetic reference timing without loading either speech model."""
import base64
import io
import wave

import pytest

from tools.evaluate_speech import active_intervals, fixture


def test_activity_threshold_gaps_and_last_frame():
    assert list(active_intervals([0] * 441 + [100] * 441)) == []
    sound = [150] * 441
    # Bridge a 240 ms gap. A 260 ms gap should split the interval.
    samples = sound + [0] * (12 * 441) + sound + [0] * (13 * 441) + sound[:70]
    first, second = list(active_intervals(samples))
    assert first == (0, 0.28)
    assert second == (0.54, len(samples) / 22050)


def test_synthetic_labels_follow_audio_including_inserted_gap():
    buf = io.BytesIO()
    with wave.open(buf, "wb") as f:
        f.setparams((1, 2, 22050, 0, "NONE", ""))
        f.writeframes(bytes(882) + b"\x00\x03" * 441)
    audio = base64.b64encode(buf.getvalue())
    pcm, clips, active = fixture([{"speaker": s, "wav": audio} for s in ("A", "B")])
    assert len(pcm) / 44100 == 1.08
    assert clips == [(0, 0.04, "A"), (0.54, 0.58, "B")]
    assert [label for _, _, label in active] == ["A", "B"]
    assert [a for a, _, _ in active] == pytest.approx([0.02, 0.56])
    assert [b for _, b, _ in active] == pytest.approx([0.04, 0.58])
