"""Validate encrypted recordings before mixing the pause-free capture timeline."""
import hashlib
import struct
import subprocess
import wave

import httpx
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from app.core.config import get_settings
from app.core.keywrap import unwrap_session_key
from app.core.storage import _signed_request_url


def download(recording, target):
    size = recording.size_bytes
    if not size or not 0 < size <= get_settings().max_track_bytes:
        raise ValueError("invalid_size")
    url, headers = _signed_request_url("GET", recording.storage_path, {},
                                       hashlib.sha256(b"").hexdigest())
    digest = hashlib.sha256()
    with httpx.stream("GET", url, headers=headers, timeout=60) as response:
        response.raise_for_status()
        with target.open("wb") as out:
            for data in response.iter_raw(1024 * 256):
                if out.tell() + len(data) > size:
                    raise ValueError("invalid_size")
                digest.update(data)
                out.write(data)
    if target.stat().st_size != size or digest.hexdigest() != recording.sha256:
        raise ValueError("checksum_mismatch")


def decrypt(source, output, recording):
    metadata = recording.audio_track_metadata
    rate, channels = metadata["sample_rate"], metadata["channels"]
    if (recording.format != "pcm16le" or not 8000 <= rate <= 192000
            or not 1 <= channels <= 8):
        raise ValueError("invalid_audio_format")
    cipher = AESGCM(unwrap_session_key(recording.encrypted_key))
    frames = counter = 0
    last_offset = -1
    prefix = None
    max_frames = get_settings().max_audio_seconds * rate
    with source.open("rb") as encrypted, output.open("wb") as pcm:
        while header := encrypted.read(12):
            if len(header) != 12:
                raise ValueError("truncated_header")
            size, offset = struct.unpack("<IQ", header)
            if not 28 < size <= 16 * 1024 * 1024 or offset < last_offset:
                raise ValueError("invalid_chunk")
            body = encrypted.read(size)
            if len(body) != size:
                raise ValueError("truncated_chunk")
            track, sequence = struct.unpack(">IQ", body[:12])
            counter += 1
            if prefix is None:
                prefix = track
            if (track != prefix or track not in (0, {"system": 1, "mic": 2}[recording.track])
                    or sequence != counter):
                raise ValueError("invalid_nonce")
            # Legacy prefix 0 used sample counts and rounded every chunk.
            # Reconstruct its continuous timeline from authenticated PCM frames.
            if (track and offset != frames * 1000 // rate) or offset > 1000 * channels * max_frames // rate:
                raise ValueError("invalid_offset")
            data = cipher.decrypt(body[:12], body[12:], None)
            if len(data) % (2 * channels):
                raise ValueError("unaligned_pcm")
            frames += len(data) // (2 * channels)
            if frames > max_frames:
                raise ValueError("audio_too_long")
            pcm.write(data)
            last_offset = offset
    if not frames:
        raise ValueError("empty_track")
    return rate, channels, frames


def normalize(tracks, directory):
    if not 1 <= len(tracks) <= 2:
        raise ValueError("invalid_tracks")
    cmd = ["ffmpeg", "-nostdin", "-v", "error", "-y"]
    filters = []
    for i, recording in enumerate(tracks):
        encrypted = directory / f"{i}.bin"
        pcm = directory / f"{i}.pcm"
        download(recording, encrypted)
        rate, channels, _ = decrypt(encrypted, pcm, recording)
        encrypted.unlink()
        cmd += ["-f", "s16le", "-ar", str(rate), "-ac", str(channels), "-i", str(pcm)]
        filters.append(f"[{i}:a]aresample=16000,aformat=channel_layouts=mono[t{i}]")
    inputs = "".join(f"[t{i}]" for i in range(len(tracks)))
    filters.append(f"{inputs}amix=inputs={len(tracks)}:duration=longest:normalize=1[out]")
    wav = directory / "mix.wav"
    cmd += ["-filter_complex", ";".join(filters), "-map", "[out]", "-c:a", "pcm_s16le", str(wav)]
    subprocess.run(cmd, timeout=get_settings().ffmpeg_timeout, check=True,
                   stderr=subprocess.DEVNULL)
    with wave.open(str(wav)) as f:
        if (f.getnchannels(), f.getframerate(), f.getsampwidth()) != (1, 16000, 2) or not f.getnframes():
            raise ValueError("invalid_mix")
        duration = f.getnframes() * 1000 // 16000
    return wav, duration
