"""Local speech recognition with faster-whisper (word timestamps).

Runs fully on CPU. No audio ever leaves the machine.
"""

from __future__ import annotations

import subprocess
from pathlib import Path


def extract_audio(video: Path, wav_path: Path, sample_rate: int = 16000) -> Path:
    """Extract mono 16 kHz WAV audio from *video*."""
    cmd = [
        "ffmpeg", "-y", "-v", "error",
        "-i", str(video),
        "-vn", "-ac", "1", "-ar", str(sample_rate),
        str(wav_path),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0 or not wav_path.exists():
        raise RuntimeError(f"audio extraction failed: {proc.stderr.strip()}")
    return wav_path


def transcribe(wav_path: Path, model: str = "base", language: str | None = None,
               script: str = "hans"):
    """Transcribe *wav_path*.

    Returns (words, segments, detected_language) where words is a list of
    {"start": float, "end": float, "text": str} dicts.

    Whisper often returns Traditional characters for Mandarin; with
    script="hans" (the default) Chinese text is converted to Simplified,
    which is what mainland platforms (Douyin / Channels / Xiaohongshu) use.
    """
    from faster_whisper import WhisperModel

    whisper = WhisperModel(model, device="cpu", compute_type="int8")
    segments, info = whisper.transcribe(
        str(wav_path),
        language=language,
        word_timestamps=True,
        vad_filter=True,
    )
    words: list[dict] = []
    seg_list: list[dict] = []
    for seg in segments:
        seg_list.append({"start": seg.start, "end": seg.end, "text": seg.text.strip()})
        for w in seg.words or []:
            words.append({"start": w.start, "end": w.end, "text": w.word.strip()})
    if script == "hans" and info.language and info.language.startswith("zh"):
        from opencc import OpenCC
        cc = OpenCC("t2s")
        for w in words:
            w["text"] = cc.convert(w["text"])
        for s in seg_list:
            s["text"] = cc.convert(s["text"])
    return words, seg_list, info.language
