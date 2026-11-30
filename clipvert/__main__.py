"""ClipVert CLI: paste a link (or a local file), get captioned 9:16 clips.

Pipeline (all local, nothing uploaded):
  1. download / copy the source video
  2. extract audio, transcribe locally with faster-whisper (word timings)
  3. score moments: speech density + loudness jumps + hook words
  4. render 1080x1920 clips with karaoke subtitles burned in
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import tempfile
from pathlib import Path

from .download import prepare_source
from .moments import find_moments
from .render import build_ass, render_clip, write_srt
from .transcribe import extract_audio, transcribe


def video_duration(video: Path) -> float:
    proc = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "csv=p=0", str(video)],
        capture_output=True, text=True,
    )
    try:
        return float(proc.stdout.strip())
    except ValueError:
        return 0.0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        prog="clipvert",
        description="Paste a link, get captioned 9:16 clips. Free, local, Chinese-first.",
    )
    ap.add_argument("source", help="video URL (YouTube/Twitch/Kick/...) or local file")
    ap.add_argument("--clips", type=int, default=3, help="how many clips to make (default 3)")
    ap.add_argument("--min-len", type=float, default=30, help="min clip length in seconds")
    ap.add_argument("--max-len", type=float, default=60, help="max clip length in seconds")
    ap.add_argument("--lang", default=None, help="transcription language, e.g. zh (default: auto)")
    ap.add_argument("--script", default="hans", choices=["hans", "hant"],
                    help="Chinese script: hans (Simplified, default) or hant (keep Traditional)")
    ap.add_argument("--model", default="base",
                    help="whisper model: tiny/base/small/medium/large-v3 (default base)")
    ap.add_argument("--out", default="clips", help="output directory (default ./clips)")
    ap.add_argument("--keep-work", action="store_true", help="keep the work directory")
    args = ap.parse_args(argv)

    out_dir = Path(args.out).expanduser().resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    tmp = Path(tempfile.mkdtemp(prefix="clipvert-", dir=str(out_dir)))

    try:
        video = prepare_source(args.source, tmp)
        duration = video_duration(video)
        print(f"    source: {duration:.1f}s")

        wav = tmp / "audio.wav"
        print("[2/5] extracting audio")
        extract_audio(video, wav)

        print(f"[3/5] transcribing locally (whisper {args.model})")
        words, _segments, lang = transcribe(wav, model=args.model, language=args.lang,
                                            script=args.script)
        print(f"    detected language: {lang}, {len(words)} words")
        if not words:
            print("no speech found in the source; nothing to clip.")
            return 2

        print("[4/5] scoring moments")
        from .moments import energy_curve
        energy = energy_curve(str(video))
        moments = find_moments(words, energy, duration,
                               count=args.clips, min_len=args.min_len,
                               max_len=args.max_len)
        print(f"    {len(moments)} moment(s) picked")

        print("[5/5] rendering 1080x1920 clips")
        manifest = []
        for i, m in enumerate(moments, 1):
            ass_path = tmp / f"clip_{i}.ass"
            ass_path.write_text(build_ass(words, m.start, m.end), encoding="utf-8")
            clip_path = out_dir / f"clip_{i:02d}_{m.start:.0f}s.mp4"
            render_clip(video, ass_path, m.start, m.end, clip_path)
            srt_path = clip_path.with_suffix(".srt")
            write_srt(words, m.start, m.end, srt_path)
            manifest.append({
                "index": i, "title": m.title,
                "start": round(m.start, 2), "end": round(m.end, 2),
                "duration": round(m.end - m.start, 2),
                "score": round(m.score, 3),
                "file": clip_path.name, "srt": srt_path.name,
                "text": m.text,
            })
            print(f"    [{i}] {m.title}  {m.start:.1f}s–{m.end:.1f}s  -> {clip_path.name}")

        (out_dir / "clips.json").write_text(
            json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"done. {len(manifest)} clip(s) in {out_dir}")
        return 0
    finally:
        if not args.keep_work:
            import shutil
            shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
