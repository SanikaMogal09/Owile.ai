"""One offline, disposable inference process per capture. stdin/stdout are private pipes."""
import base64
import json
import re
import sys
from pathlib import Path

import numpy as np


def cached(repo, filename):
    folder = Path("/models") / ("models--" + repo.replace("/", "--"))
    version = (folder / "refs/main").read_text().strip()
    return folder / "snapshots" / version / filename


def unit(vector):
    return vector / max(float(np.linalg.norm(vector)), 1e-8)


class Notebook:
    """Extractive notes and answers. References are indices into this session only."""
    def __init__(self):
        import onnxruntime as ort
        from tokenizers import Tokenizer
        repo = "sentence-transformers/all-MiniLM-L6-v2"
        self.tokenizer = Tokenizer.from_file(str(cached(repo, "tokenizer.json")))
        self.tokenizer.no_padding()
        self.tokenizer.enable_truncation(max_length=256)
        options = ort.SessionOptions()
        options.intra_op_num_threads = 2
        self.model = ort.InferenceSession(str(cached(repo, "onnx/model_quint8_avx2.onnx")),
                                          options, providers=["CPUExecutionProvider"])
        self.vectors = []
        self.actions = []
        self.decisions = []

    def embed(self, text):
        ids = np.array([self.tokenizer.encode(text).ids], dtype=np.int64)
        inputs = {"input_ids": ids, "attention_mask": np.ones_like(ids),
                  "token_type_ids": np.zeros_like(ids)}
        hidden = self.model.run(None, inputs)[0][0]
        return unit(hidden.mean(axis=0))

    def add(self, text):
        i = len(self.vectors)
        self.vectors.append(self.embed(text))
        # ponytail: English cue phrases mark candidates until task extraction is available.
        if re.search(r"\b(i will|we will|i['’]ll|we['’]ll|please|need to|action item|follow up|assigned to)\b", text, re.I):
            self.actions.append(i)
        if re.search(r"\b(decided|agreed|approved|confirmed|decision is|settled on|we chose)\b", text, re.I):
            self.decisions.append(i)
        # Prefer central, recent statements and avoid repeating near duplicates.
        matrix = np.stack(self.vectors[-60:])
        scores = matrix @ unit(matrix.mean(axis=0)) + np.linspace(0, .16, len(matrix))
        highlights = []
        for n in np.argsort(-scores):
            if all(matrix[n] @ matrix[j] < .78 for j in highlights):
                highlights.append(int(n))
            if len(highlights) == 3:
                break
        offset = i + 1 - len(matrix)
        return {"summary": sorted(offset + j for j in highlights),
                "actions": self.actions[-8:], "decisions": self.decisions[-8:]}

    def answer(self, question):
        if not self.vectors:
            return []
        similarity = np.stack(self.vectors) @ self.embed(question)
        cutoff = max(.35, float(similarity.max()) - .12)
        return [int(n) for n in np.argsort(-similarity)[:3] if similarity[n] >= cutoff]


class Voices:
    """Use Community-1's voice encoder to cluster provisional remote voices."""
    def __init__(self):
        import torch
        from pyannote.audio import Model
        from pyannote.audio.core.task import Problem, Resolution, Specifications
        file = cached("pyannote/speaker-diarization-community-1", "embedding/pytorch_model.bin")
        with torch.serialization.safe_globals([Problem, Resolution, Specifications]):
            self.model = Model.from_pretrained(str(file)).eval()
        self.centers = []

    def label(self, samples):
        import torch
        if len(samples) < 16000:
            return "Remote"
        with torch.inference_mode():
            vector = unit(self.model(torch.from_numpy(samples)[None, None])[0].numpy())
        if not np.isfinite(vector).all():
            return "Remote"
        scores = [float(c @ vector) for c in self.centers]
        if scores and max(scores) >= .45:
            n = int(np.argmax(scores))
            self.centers[n] = unit(.8 * self.centers[n] + .2 * vector)
        else:
            n = len(self.centers)
            self.centers.append(vector)
        return f"Speaker {n + 1}"


def captions(model, voices, packet):
    from scipy.signal import resample_poly
    raw = np.frombuffer(base64.b64decode(packet["pcm"], validate=True), dtype="<i2")
    audio = raw.reshape(-1, packet["channels"]).mean(axis=1, dtype=np.float32) / 32768
    if not len(audio) or np.max(np.abs(audio)) < .003:
        return
    audio = resample_poly(audio, 16000, packet["rate"]).astype(np.float32)
    segments, _ = model.transcribe(audio, beam_size=1, vad_filter=True,
                                   vad_parameters={"min_silence_duration_ms": 350},
                                   condition_on_previous_text=False)
    segments = list(segments)
    for i, seg in enumerate(segments):
        text = seg.text.strip()
        if not text:
            continue
        speaker = "Microphone"
        if packet["system"]:
            start, end = round(seg.start * 16000), round(seg.end * 16000)
            # Very short segments are unreliable for estimating a voice.
            if end - start < 40000 and i + 1 < len(segments) and segments[i+1].start - seg.end < .8:
                end = round(segments[i+1].end * 16000)
            speaker = voices.label(audio[start:end]) if voices else "Remote"
        # Keep the actual speech span separate from the extra context used for voice matching.
        start_ms = max(0, round(seg.start * 1000))
        end_ms = min(len(audio) // 16, round(seg.end * 1000))
        if end_ms > start_ms:
            yield {"ms": packet["ms"] + start_ms, "end_ms": packet["ms"] + end_ms,
                   "speaker": speaker, "text": text}


def send(**data):
    print(json.dumps(data), flush=True)


def main():
    from faster_whisper import WhisperModel
    model = WhisperModel("tiny", device="cpu", compute_type="int8", cpu_threads=4,
                         download_root="/models", local_files_only=True)
    try:
        notes = Notebook()
    except Exception:
        notes = None
    try:
        voices = Voices()
    except Exception:
        voices = None
    send(ready=True, voices=bool(voices), notes=bool(notes))
    for line in sys.stdin:
        packet = json.loads(line)
        if "question" in packet:
            send(answer=notes.answer(packet["question"]) if notes else [])
            continue
        for row in captions(model, voices, packet):
            send(row=row, **(notes.add(row["text"]) if notes else {}))
        send(done=True)


if __name__ == "__main__":
    main()
