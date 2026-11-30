"""Download a video from a URL (yt-dlp) or prepare a local file.

Only the download mechanics live here. No copied code: this module was
written from scratch for ClipVert.
"""

from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path


def is_url(text: str) -> bool:
    return text.startswith(("http://", "https://"))


def download(url: str, out_dir: Path) -> Path:
    """Download the best <=1080p mp4 for *url* into *out_dir*.

    Returns the downloaded file path. Raises RuntimeError on failure.
    """
    out_dir.mkdir(parents=True, exist_ok=True)
    target = out_dir / "source.mp4"
    cmd = [
        sys.executable, "-m", "yt_dlp",
        "-f", "bv*[height<=1080][ext=mp4]+ba[ext=m4a]/b[height<=1080][ext=mp4]/b",
        "--merge-output-format", "mp4",
        "--no-playlist",
        "-o", str(target),
        url,
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0 or not target.exists():
        tail = (proc.stderr or proc.stdout or "").strip().splitlines()[-5:]
        raise RuntimeError("download failed: " + " | ".join(tail))
    return target


def prepare_source(source: str, out_dir: Path) -> Path:
    """Return a local video path for a URL or a local file path."""
    if is_url(source):
        print(f"[1/5] downloading {source}")
        return download(source, out_dir)
    path = Path(source).expanduser()
    if not path.exists():
        raise FileNotFoundError(f"source not found: {source}")
    print(f"[1/5] using local file {path}")
    dest = out_dir / "source.mp4"
    if path.resolve() != dest.resolve():
        shutil.copyfile(path, dest)
    return dest
