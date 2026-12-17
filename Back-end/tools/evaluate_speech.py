"""Offline synthetic speech evaluation. Run via evaluate-speech.ps1."""
import base64
import io
import json
import re
import signal
import subprocess
import sys
import tempfile
import wave
from pathlib import Path
from time import monotonic

from app.workers import speech


def active_intervals(samples):
    """Estimate speech in clean synthetic PCM independently of the tested models."""
    # 20 ms frames, -50 dBFS RMS. Keep gaps shorter than 250 ms within words.
    start = end = None
    for i in range(0, len(samples), 441):
        frame = samples[i:i + 441]
        if sum(x*x for x in frame) < len(frame) * 32768**2 * 1e-5:
            continue
        if end is not None and i - end >= 0.25 * 22050:
            yield start / 22050, end / 22050
            start = None
        if start is None:
            start = i
        end = i + len(frame)
    if start is not None:
        yield start / 22050, end / 22050


def fixture(clips):
    pcm = bytearray()
    reference = []
    active = []
    for clip in clips:
        with wave.open(io.BytesIO(base64.b64decode(clip["wav"]))) as f:
            if f.getparams()[:3] != (1, 2, 22050):
                raise ValueError("Expected mono PCM16 at 22050 Hz")
            start = len(pcm) / 44100
            raw = f.readframes(f.getnframes())
            pcm.extend(raw)
            active.extend((start + a, start + b, clip["speaker"])
                          for a, b in active_intervals(memoryview(raw).cast("h")))
            reference.append((start, len(pcm) / 44100, clip["speaker"]))
            pcm.extend(bytes(22050))  # Half a second of silence.
    return pcm, reference, active


def score(clips, reference, active, duration, words, turns, segments):
    from torchaudio.functional import edit_distance
    from pyannote.core import Annotation, Segment, Timeline
    from pyannote.metrics.diarization import DiarizationErrorRate

    def tokens(text):
        return re.findall(r"[a-z0-9]+", text.lower())

    expected = tokens(" ".join(c["text"] for c in clips))
    actual = tokens(" ".join(w[2] for w in words))
    edits = edit_distance(expected, actual)
    print(f"WER {edits / len(expected):.2%} ({edits}/{len(expected)})")
    hyp = Annotation()
    for start, end, label in turns:
        hyp[Segment(start / 1000, end / 1000)] = label
    region = Timeline([Segment(0, duration / 1000)])

    def report(name, intervals):
        ref = Annotation()
        for start, end, label in intervals:
            ref[Segment(start, end)] = label
        metric = DiarizationErrorRate(collar=0, skip_overlap=False)
        detail = metric(ref, hyp, uem=region, detailed=True)
        print(name, {k: round(float(v), 4) for k, v in detail.items()})
        return metric.optimal_mapping(ref, hyp)

    report("Clip DER", reference)
    mapping = report("Speech activity DER estimate", active)
    correct = 0
    for start, end, label in reference:
        overlap = [(min(end, b / 1000) - max(start, a / 1000), speaker)
                   for a, b, _, speaker in segments]
        duration, best = max(overlap, key=lambda item: item[0])
        correct += int(duration > 0 and mapping.get(best) == label)
    print(f"Speaker turns {correct}/{len(reference)}, speakers {len(hyp.labels())}")
    if correct != len(reference) or len(hyp.labels()) != 2:
        raise RuntimeError("Unexpected speaker attribution")


def main(data):
    pcm, reference, active = fixture(data["clips"])
    if data["long"]:
        size = 1800 * 44100
        pcm = (pcm * (size // len(pcm) + 1))[:size]
    duration = len(pcm) * 1000 // 44100
    print(f"Audio {duration} ms", flush=True)
    with tempfile.TemporaryDirectory() as tmp:
        wav = Path(tmp) / "input.wav"
        subprocess.run(["ffmpeg", "-v", "error", "-f", "s16le", "-ar", "22050",
                        "-ac", "1", "-i", "pipe:0", "-ar", "16000", str(wav)],
                       input=pcm, check=True)
        stage = "transcription"
        start = monotonic()

        def over_budget(*_):
            raise TimeoutError(f"Five-minute budget exhausted during {stage} "
                               f"({monotonic() - start:.1f}s)")

        if data["long"]:
            signal.signal(signal.SIGALRM, over_budget)
            signal.alarm(300)
        words, language = speech.transcribe(wav, duration)
        stage = "diarization and alignment"
        middle = monotonic()
        print(f"ASR {middle-start:.2f}s, language {language}", flush=True)
        turns = speech.diarize(wav)
        segments = speech.align(words, turns)
        end = monotonic()
        signal.alarm(0)
        print(f"Diarization + alignment {end-middle:.2f}s, total {end-start:.2f}s")
        if not words or not turns or not segments:
            raise RuntimeError("Incomplete processing")
        if not data["long"]:
            score(data["clips"], reference, active, duration, words, turns, segments)
        elif end - start > 300:
            raise RuntimeError("Inference exceeded the five-minute target")


if __name__ == "__main__":
    main(json.load(sys.stdin))
