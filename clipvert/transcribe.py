"""Local speech recognition with faster-whisper (word timestamps).

Runs fully on CPU. No audio ever leaves the machine.
"""

from __future__ import annotations

import difflib
import subprocess
from pathlib import Path


# Common Chinese homophone / near-homophone slips Whisper makes on
# spoken Mandarin (tiny/base especially). Applied longest-first to the
# joined transcript, then mapped back onto the word timings, so the
# karaoke subtitles show the intended words, not the misheard ones.
# Only phrases that are wrong far more often than right are listed here.
CORRECTIONS: list[tuple[str, str]] = [
    ("视疲", "视频"),
    ("慰什么", "为什么"),
    ("暴管", "爆款"),
    ("报款", "爆款"),
    ("画走", "划走"),
    ("话走", "划走"),
    ("常实", "常识"),
    ("突点", "铺垫"),
    ("浮电", "铺垫"),
    ("想前一", "讲前因"),
    ("前一后果", "前因后果"),
    ("钱也后果", "前因后果"),
    ("玩拨率", "完播率"),
    ("玩玻璃", "完播率"),
    ("每时5秒", "每十五秒"),
    ("加特效就不了", "加特效救不了"),
    ("你再剪", "你在剪"),
    ("金据", "金句"),
    ("乎医疗", "出乎意料"),
    ("抓主人", "抓住人"),
    ("节尾", "结尾"),
    ("减疾", "剪辑"),
    ("炫疾", "炫技"),
    ("悬集", "炫技"),
    ("的月好", "得越好"),
    ("理解的越", "理解得越"),
    ("勾子", "钩子"),
    ("带著", "带着"),
    ("怎么台", "怎么排"),
    ("哪里盖快", "哪里该快"),
    ("哪里盖慢", "哪里该慢"),
    ("500条", "五百条"),
]


def _apply_corrections(words: list[dict]) -> list[dict]:
    """Apply CORRECTIONS to the joined word text, keeping timings.

    The replacements run on the whole transcript (longest phrase first),
    then difflib maps each original word's character span onto the
    corrected string, so every word keeps its start/end times.
    """
    if not words:
        return words
    text = "".join(w["text"] for w in words)
    corrected = text
    for wrong, right in sorted(CORRECTIONS, key=lambda p: -len(p[0])):
        corrected = corrected.replace(wrong, right)
    if corrected == text:
        return words
    # char-level map: original index -> corrected index
    matcher = difflib.SequenceMatcher(None, text, corrected, autojunk=False)
    index_map = [0] * (len(text) + 1)
    for a, b, size in matcher.get_matching_blocks():
        for i in range(size):
            index_map[a + i] = b + i
    index_map[len(text)] = len(corrected)
    # fill gaps (inserted/deleted regions): carry the next mapped index
    for i in range(len(text) - 1, -1, -1):
        if index_map[i] == 0 and i > 0:
            index_map[i] = index_map[i + 1]
    out: list[dict] = []
    pos = 0
    for w in words:
        n = len(w["text"])
        a, b = index_map[pos], index_map[pos + n]
        pos += n
        new_text = corrected[a:b]
        if not new_text:
            continue
        out.append({"start": w["start"], "end": w["end"], "text": new_text})
    return out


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
    words = _apply_corrections(words)
    # keep segment texts consistent with the corrected words
    if words:
        for s in seg_list:
            span = [w for w in words if w["start"] >= s["start"] - 0.01
                    and w["end"] <= s["end"] + 0.01]
            if span:
                s["text"] = "".join(w["text"] for w in span)
    return words, seg_list, info.language
