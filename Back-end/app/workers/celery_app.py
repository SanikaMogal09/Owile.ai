"""One beat scheduler per deployment. Redis carries job IDs only."""
import logging
import subprocess
import tempfile
import threading
from pathlib import Path
from time import monotonic

import httpx
from celery import Celery
from cryptography.exceptions import InvalidTag
from sqlalchemy.exc import OperationalError

from app.core.config import get_settings
from app.workers import jobs, speech
from app.workers.audio import normalize

app = Celery("owlie", broker=get_settings().redis_url)
app.conf.update(
    task_ignore_result=True, worker_prefetch_multiplier=1,
    broker_connection_retry_on_startup=True,
    beat_schedule={"dispatch": {"task": "owlie.dispatch", "schedule": 15.0,
                                 "options": {"expires": 30}}},
)
log = logging.getLogger(__name__)


@app.task(name="owlie.dispatch")
def dispatch():
    for job_id in jobs.due_jobs():
        process.delay(job_id)


def renew(job, stop):
    while not stop.wait(30):
        try:
            if not jobs.heartbeat(job):
                break
        except OperationalError:
            log.warning("Heartbeat unavailable for job %s", job.id)


@app.task(name="owlie.process", acks_late=True, reject_on_worker_lost=True)
def process(job_id):
    claimed = jobs.claim(job_id)
    if not claimed:
        return
    job, tracks = claimed
    stop = threading.Event()
    thread = threading.Thread(target=renew, args=(job, stop), daemon=True)
    thread.start()
    started = monotonic()
    try:
        if not tracks or any(r.upload_status != "uploaded" for r in tracks):
            raise ValueError("invalid_tracks")
        with tempfile.TemporaryDirectory(prefix="owlie-") as tmp:
            wav, duration = normalize(tracks, Path(tmp))
            if not jobs.heartbeat(job, stage="transcribing", progress=30):
                return
            if job.retry_speakers:
                words, language = jobs.saved_words(job), job.language
            else:
                words, language = speech.transcribe(wav, duration)
            if not jobs.heartbeat(job, stage="diarizing", progress=70):
                return
            try:
                turns = speech.diarize(wav) if words else []
                if words and not turns:
                    raise ValueError("no_speaker_turns")
            except Exception as exc:
                # Preserve word boundaries for a speaker-only retry.
                log.warning("Diarization unavailable for job %s (%s)", job.id, type(exc).__name__)
                jobs.finish(job, segments=[(*word, None) for word in words],
                            language=language, error="diarization_unavailable")
                return
            if jobs.heartbeat(job, stage="aligning", progress=90):
                jobs.finish(job, segments=speech.align(words, turns), language=language)
    except (ValueError, InvalidTag, KeyError, TypeError, subprocess.CalledProcessError):
        jobs.finish(job, error="invalid_recording")
    except Exception as exc:
        retryable = isinstance(exc, (httpx.TransportError, OperationalError, OSError,
                                     subprocess.TimeoutExpired))
        if isinstance(exc, httpx.HTTPStatusError):
            retryable = exc.response.status_code in (408, 429) or exc.response.status_code >= 500
        log.warning("Processing failed for job %s (%s)", job.id, type(exc).__name__)
        jobs.finish(job, error="processing_failed", transient=retryable)
    finally:
        stop.set()
        thread.join(timeout=5)
        log.info("Job %s attempt %d took %.2fs", job.id, job.attempts, monotonic() - started)
