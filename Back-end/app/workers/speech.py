"""Inference dependencies load only inside worker processes."""
from functools import lru_cache
from pathlib import Path

from app.core.config import get_settings


@lru_cache(maxsize=1)
def whisper():
    from faster_whisper import WhisperModel
    s = get_settings()
    return WhisperModel(s.whisper_model, device=s.whisper_device,
                        compute_type=s.whisper_compute_type, download_root=s.model_cache_dir)


def transcribe(wav, duration):
    segments, info = whisper().transcribe(str(wav), word_timestamps=True, vad_filter=True)
    words = []
    for segment in segments:
        for w in segment.words or (segment,):
            text = w.word if hasattr(w, "word") else w.text
            start = max(0, round(w.start * 1000))
            end = min(duration, round(w.end * 1000))
            if text.strip() and start <= end:
                words.append((start, end, text))
    return words, info.language


@lru_cache(maxsize=1)
def speaker_model():
    s = get_settings()
    if not s.hf_token and not Path(s.diarization_model).exists():
        raise RuntimeError("diarization_model_unavailable")
    import torch
    from pyannote.audio import Pipeline
    from pyannote.audio.core.task import Problem, Resolution, Specifications

    # Community-1 embeds these task descriptors alongside its weights.
    with torch.serialization.safe_globals([Problem, Resolution, Specifications]):
        model = Pipeline.from_pretrained(s.diarization_model, token=s.hf_token or None,
                                         cache_dir=s.model_cache_dir)
    if s.whisper_device == "cuda":
        model.to(torch.device("cuda"))
    return model


def diarize(wav):
    annotation = speaker_model()(str(wav)).exclusive_speaker_diarization
    return [(round(t.start * 1000), round(t.end * 1000), label)
            for t, _, label in annotation.itertracks(yield_label=True)]


def align(words, turns):
    """Use greatest positive overlap. A tie between speakers stays unassigned."""
    turns = sorted(turns)
    segments = []
    first = 0
    for start, end, text in sorted(words, key=lambda word: word[0]):
        while first < len(turns) and turns[first][1] <= start:
            first += 1
        best, speaker = 0, None
        for i in range(first, len(turns)):
            left, right, label = turns[i]
            if left >= end:
                break
            overlap = min(end, right) - max(start, left)
            if overlap > best:
                best, speaker = overlap, label
            elif overlap == best and label != speaker:
                speaker = None
        if (segments and segments[-1][3] == speaker and start - segments[-1][1] < 1200
                and end - segments[-1][0] <= 15000):
            a, b, previous, _ = segments[-1]
            segments[-1] = (a, max(b, end), previous + text, speaker)
        else:
            segments.append((start, end, text, speaker))
    return segments
