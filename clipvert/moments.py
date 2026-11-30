"""Find the good moments: score candidate clips from transcript + loudness.

Signals (all computed locally, no LLM needed for v0.1):
- speech density: how much is actually said per second;
- loudness jump: sudden energy rise vs the previous two minutes;
- hook words: questions, exclamations, numbers, "pay attention" phrases.

Candidates snap to sentence boundaries and never overlap.
"""

from __future__ import annotations

import re
import subprocess
from dataclasses import dataclass

import numpy as np

END_PUNCT = set("。！？；.…!?;…")
HOOK_WORDS = [
    # Chinese hooks
    "为什么", "其实", "关键", "注意", "记住", "千万", "秘密", "真相",
    "第一", "最后", "如果你", "你知道吗", "竟然", "原来", "比如",
    "举个例子", "总结", "重点", "千万别", "一定", "必须", "如何",
    "怎么", "揭秘", "干货", "震惊", "想不到", "最",
    # English hooks
    "why", "secret", "truth", "amazing", "incredible", "never", "always",
    "first", "finally", "how to", "shocking", "unbelievable", "wait",
    "look", "listen", "remember", "important", "key",
]


@dataclass
class Clip:
    start: float
    end: float
    score: float
    title: str
    text: str


def energy_curve(video_path: str, sample_rate: int = 16000, win: float = 0.5) -> np.ndarray:
    """RMS energy per *win* seconds, decoded straight from the video."""
    cmd = [
        "ffmpeg", "-v", "error", "-i", video_path,
        "-vn", "-ac", "1", "-ar", str(sample_rate), "-f", "f32le", "-",
    ]
    proc = subprocess.run(cmd, capture_output=True)
    if proc.returncode != 0 or not proc.stdout:
        return np.zeros(1)
    samples = np.frombuffer(proc.stdout, dtype=np.float32)
    n = max(1, int(sample_rate * win))
    frames = samples[: len(samples) // n * n].reshape(-1, n)
    return np.sqrt((frames.astype(np.float64) ** 2).mean(axis=1) + 1e-12)


def _sentences(words: list[dict]) -> list[dict]:
    """Group words into sentences on punctuation or long pauses."""
    sentences: list[dict] = []
    cur: list[dict] = []
    for i, w in enumerate(words):
        if cur and w["start"] - cur[-1]["end"] > 0.8:
            sentences.append(_pack(cur))
            cur = []
        cur.append(w)
        text = w["text"]
        if text and text[-1] in END_PUNCT and len(cur) >= 2:
            sentences.append(_pack(cur))
            cur = []
        elif len(cur) >= 40:  # run-on safety valve
            sentences.append(_pack(cur))
            cur = []
    if cur:
        sentences.append(_pack(cur))
    return sentences


def _pack(words: list[dict]) -> dict:
    return {
        "start": words[0]["start"],
        "end": words[-1]["end"],
        "text": "".join(w["text"] for w in words).strip(),
        "words": words,
    }


def _hook_bonus(text: str) -> float:
    low = text.lower()
    hits = sum(1 for h in HOOK_WORDS if h in low)
    return min(1.0, hits / 3.0)


def find_moments(
    words: list[dict],
    energy: np.ndarray,
    duration: float,
    count: int = 3,
    min_len: float = 30,
    max_len: float = 60,
) -> list[Clip]:
    """Return up to *count* non-overlapping clips, best first by score."""
    if not words:
        return []
    if duration <= min_len:
        text = "".join(w["text"] for w in words)
        title = _title(text, 1)
        return [Clip(0.0, duration, 1.0, title, text)]

    sentences = _sentences(words)
    win_sec = 0.5  # must match energy_curve default

    def mean_energy(t0: float, t1: float) -> float:
        a, b = int(t0 / win_sec), max(int(t1 / win_sec), int(t0 / win_sec) + 1)
        a, b = max(0, a), min(len(energy), b)
        return float(energy[a:b].mean()) if b > a else 0.0

    candidates: list[Clip] = []
    for i, s in enumerate(sentences):
        total = 0.0
        text_parts: list[str] = []
        for j in range(i, len(sentences)):
            seg = sentences[j]
            total = seg["end"] - s["start"]
            if total > max_len:
                break
            text_parts.append(seg["text"])
            if total < min_len:
                continue
            text = "".join(text_parts)
            n_words = sum(len(x["words"]) for x in sentences[i : j + 1])
            density = min(1.0, (n_words / max(total, 1)) / 3.0)
            baseline = mean_energy(max(0.0, s["start"] - 120), s["start"])
            jump = 0.0
            if baseline > 1e-6:
                jump = min(1.0, max(0.0, mean_energy(s["start"], seg["end"]) / baseline - 1.0))
            score = 0.5 * density + 0.3 * jump + 0.2 * _hook_bonus(text)
            candidates.append(Clip(s["start"], seg["end"], score, _title(text, 1), text))

    candidates.sort(key=lambda c: c.score, reverse=True)
    picked: list[Clip] = []
    for cand in candidates:
        overlaps = any(
            cand.start < p.end - 1 and cand.end > p.start + 1 for p in picked
        )
        if not overlaps:
            picked.append(cand)
        if len(picked) >= count:
            break
    picked.sort(key=lambda c: c.start)
    for idx, c in enumerate(picked, 1):
        if c.title.startswith("精彩片段"):
            c.title = _title(c.text, idx)
    return picked


def _title(text: str, idx: int) -> str:
    clean = re.sub(r"\s+", "", text).strip("，。！？；、…")
    if not clean:
        return f"精彩片段 {idx}"
    return clean[:20]
