"""Render 1080x1920 clips with burned-in karaoke subtitles.

- Video is scaled/cropped to 9:16 (centre crop for landscape, pad-safe for
  anything narrower).
- Subtitles are ASS with per-word karaoke timing: the spoken word turns
  yellow while the rest of the line stays white.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

FONT = "Noto Sans CJK SC"
MAX_LINE_CHARS = 14
MAX_LINE_SECS = 2.2


def _ass_time(t: float) -> str:
    t = max(0.0, t)
    h = int(t // 3600)
    m = int((t % 3600) // 60)
    s = t % 60
    return f"{h}:{m:02d}:{s:05.2f}"


def _escape(text: str) -> str:
    return text.replace("\\", "\\\\").replace("{", "\\{").replace("}", "\\}")


def build_ass(words: list[dict], clip_start: float, clip_end: float) -> str:
    """Build an ASS subtitle document for the words inside one clip."""
    lines: list[list[dict]] = []
    cur: list[dict] = []
    chars = 0
    for w in words:
        if w["end"] < clip_start or w["start"] > clip_end:
            continue
        w = {"start": max(w["start"], clip_start), "end": min(w["end"], clip_end),
             "text": w["text"]}
        if cur and (chars + len(w["text"]) > MAX_LINE_CHARS
                    or w["end"] - cur[0]["start"] > MAX_LINE_SECS):
            lines.append(cur)
            cur, chars = [], 0
        cur.append(w)
        chars += len(w["text"])
    if cur:
        lines.append(cur)

    events = []
    for line in lines:
        parts = []
        for w in line:
            dur_cs = max(1, round((w["end"] - w["start"]) * 100))
            parts.append(f"{{\\k{dur_cs}}}{_escape(w['text'])}")
        start = _ass_time(line[0]["start"] - clip_start)
        end = _ass_time(line[-1]["end"] - clip_start)
        events.append(f"Dialogue: 0,{start},{end},Default,,0,0,0,,{''.join(parts)}")

    return "\n".join([
        "[Script Info]",
        "ScriptType: v4.00+",
        "PlayResX: 1080",
        "PlayResY: 1920",
        "ScaledBorderAndShadow: yes",
        "",
        "[V4+ Styles]",
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, "
        "OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, "
        "ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, "
        "Alignment, MarginL, MarginR, MarginV, Encoding",
        f"Style: Default,{FONT},64,&H00FFFFFF,&H0000C8FF,&H00000000,&H80000000,"
        "-1,0,0,0,100,100,0,0,1,3,1,2,120,120,180,1",
        "",
        "[Events]",
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, "
        "Effect, Text",
        *events,
        "",
    ])


def write_srt(words: list[dict], clip_start: float, clip_end: float, path: Path) -> None:
    """Plain SRT (one cue per subtitle line) for editors and platforms."""
    lines: list[list[dict]] = []
    cur: list[dict] = []
    chars = 0
    for w in words:
        if w["end"] < clip_start or w["start"] > clip_end:
            continue
        if cur and (chars + len(w["text"]) > MAX_LINE_CHARS
                    or w["end"] - cur[0]["start"] > MAX_LINE_SECS):
            lines.append(cur)
            cur, chars = [], 0
        cur.append(w)
        chars += len(w["text"])
    if cur:
        lines.append(cur)

    def srt_time(t: float) -> str:
        t = max(0.0, t - clip_start)
        h = int(t // 3600)
        m = int((t % 3600) // 60)
        s = int(t % 60)
        ms = int((t % 1) * 1000)
        return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"

    out = []
    for i, line in enumerate(lines, 1):
        out.append(str(i))
        out.append(f"{srt_time(line[0]['start'])} --> {srt_time(line[-1]['end'])}")
        out.append("".join(w["text"] for w in line))
        out.append("")
    path.write_text("\n".join(out), encoding="utf-8")


def render_clip(video: Path, ass_path: Path, start: float, end: float, out_path: Path) -> Path:
    """Cut [start, end] from *video*, frame it 9:16, burn *ass_path* in."""
    vf = (
        "scale=1080:1920:force_original_aspect_ratio=increase,"
        "crop=1080:1920,"
        f"ass='{ass_path}'"
    )
    cmd = [
        "ffmpeg", "-y", "-v", "error",
        "-ss", f"{start:.3f}", "-to", f"{end:.3f}",
        "-i", str(video),
        "-vf", vf,
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
        "-c:a", "aac", "-b:a", "128k",
        str(out_path),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0 or not out_path.exists():
        raise RuntimeError(f"render failed: {proc.stderr.strip()[-500:]}")
    return out_path
