"""Shared WAV-to-text path for the menu app and CLI."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import wave

import numpy as np
from murmur.audio import SAMPLE_RATE
from murmur.stt import WhisperSTT
from murmur.vad import VoiceActivityDetector
from murmur.postprocess import apply_term_corrections, is_hallucination

from .cleanup import clean
from .models import selected
from .model import ModelError, resolve as resolve_model

CONFIG_DIR = Path.home() / "Library/Application Support/murdic"


def read_pcm(path):
    with wave.open(str(path), "rb") as wav:
        if (wav.getnchannels(), wav.getsampwidth(), wav.getframerate()) != (1, 2, SAMPLE_RATE):
            raise wave.Error("conversion needed")
        frames = wav.readframes(wav.getnframes())
        if len(frames) != 2 * wav.getnframes():
            raise ValueError("Incomplete WAV data")
    return np.frombuffer(frames, dtype="<i2").astype(np.float32) / 32768


def read_wav(path):
    try:
        return read_pcm(path)
    except wave.Error:
        with tempfile.TemporaryDirectory() as folder:
            converted = Path(folder) / "mono.wav"
            subprocess.run(["/usr/bin/afconvert", "-f", "WAVE", "-d", "LEI16@16000", "-c", "1",
                            str(path), str(converted)], check=True)
            return read_pcm(converted)


def optional_hook(text, directory):
    # The executable receives only the locally edited transcript on stdin.
    hook = directory / "llm-cleanup"
    if not text or not os.environ.get("MURMUR_LLM_KEY") or not os.access(hook, os.X_OK):
        return text
    try:
        result = subprocess.run([str(hook)], input=text, capture_output=True,
                                text=True, check=True, timeout=4)
        return result.stdout.strip() or text
    except (OSError, ValueError, subprocess.SubprocessError):
        print("LLM hook unavailable; using local text", file=sys.stderr)
        return text


class Pipeline:
    def __init__(self, directory=CONFIG_DIR, report=None, refetch=False, model_id=None):
        self.directory = directory
        self.model = selected(directory, model_id)
        local = resolve_model(directory, report, refetch, model=self.model)
        try:
            if self.model.engine == "cohere":
                from mlx_audio.stt import load
                self.stt = load(local)
                print("[cohere] Whisper domain_hints prompt is unsupported; skipped", file=sys.stderr)
            else:
                self.stt = WhisperSTT(local)
                if not self.stt.preload():
                    raise RuntimeError("Whisper preload failed")
        except Exception as error:
            print(f"[model] {type(error).__name__}: {error}", file=sys.stderr, flush=True)
            raise ModelError("음성 모델을 불러올 수 없습니다. 의존성을 확인하거나 엔진을 다시 시작하세요.") from error

    def run(self, path):
        started = time.perf_counter()
        audio = read_wav(path)
        raw = ""
        vad = VoiceActivityDetector()
        # A short phrase surrounded by silence should survive the voice gate.
        speech_windows = sum(vad.has_speech(audio[i:i + 4800]) for i in range(0, len(audio), 4800))
        if speech_windows:
            hints = self.directory / "hints.txt"
            prompt = ", ".join(line.strip() for line in hints.read_text().splitlines()
                               if line.strip()) if self.model.engine == "whisper" and hints.exists() else None
            if self.model.engine == "cohere":
                result = self.stt.generate(audio, language="ko", transcript_mode="clean", word_timestamps=False)
            else:
                result = self.stt.transcribe(audio, language="ko", domain_hints=prompt)
                if not result.language and not result.inference_ms:
                    raise RuntimeError("Murmur 전사 오류. 메뉴에서 엔진을 다시 시작하세요.")
            raw = result.text
        text = filter_transcript(raw, speech_windows)
        text = optional_hook(clean(text), self.directory) if text else ""
        return dict(text=text, raw=raw, audio_s=len(audio) / SAMPLE_RATE,
                    processing_ms=round((time.perf_counter() - started) * 1000, 1))


# Murmur's hallucination list includes phrases people really dictate ("감사합니다").
# Trust them when the VAD heard at least ~0.9 s of speech (three 0.3 s windows).
REAL_SPEECH_WINDOWS = 3
_PHRASES = {"도움이 되었습니다", "감사합니다", "구독과 좋아요", "날씨였습니다",
            "시청해 주셔서 감사합니다", "시청해주셔서 감사합니다", "좋아요와 구독"}


def filter_transcript(raw, speech_windows):
    """Murmur post-processing: drop Whisper hallucinations, then fix known terms."""
    text = (raw or "").strip()
    if not text:
        return ""
    if is_hallucination(text):
        phrase_only = text.rstrip(".") in _PHRASES and speech_windows >= REAL_SPEECH_WINDOWS
        if not phrase_only:
            return ""
    return apply_term_corrections(text)


def serve(pipeline, output):
    def emit(payload):
        print(json.dumps(payload, ensure_ascii=False), file=output, flush=True)
    from .models import listing
    emit({"event": "ready", **listing(pipeline.directory)})
    for line in sys.stdin:
        try:
            path = Path(json.loads(line)["wav"])
            emit({"event": "result", **pipeline.run(path)})
        except Exception as error:
            emit({"event": "error", "message": str(error)})
