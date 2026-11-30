"""ClipVert web UI: paste a link or upload a file, get captioned 9:16 clips.

Run:  python -m clipvert.web [--host 127.0.0.1] [--port 8000] [--jobs-dir ./jobs]

One job runs at a time (CPU is the bottleneck); the rest queue up.
Binds to localhost by default. Only expose it publicly behind auth.
"""

from __future__ import annotations

import argparse
import json
import queue
import threading
import time
import uuid
from pathlib import Path

from fastapi import FastAPI, File, Form, UploadFile
from fastapi.responses import FileResponse, HTMLResponse

from . import __version__
from .download import prepare_source
from .moments import energy_curve, find_moments
from .render import build_ass, render_clip, write_srt
from .transcribe import extract_audio, transcribe

BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"
JOBS_DIR = Path("./jobs").resolve()

app = FastAPI(title="ClipVert", version=__version__)
JOBS: dict[str, dict] = {}
WORK = queue.Queue()
WORKER = threading.Thread(target=lambda: _worker(), daemon=True)


def _worker() -> None:
    while True:
        job = WORK.get()
        try:
            _run_job(job)
        except Exception as exc:  # keep the worker alive; the job records it
            job["status"] = "error"
            job["error"] = str(exc)
        finally:
            WORK.task_done()


WORKER.start()


def _new_job(source: str, params: dict, enqueue: bool = True) -> dict:
    job_id = uuid.uuid4().hex[:10]
    job_dir = JOBS_DIR / job_id
    job_dir.mkdir(parents=True, exist_ok=True)
    job = {
        "id": job_id, "dir": str(job_dir),
        "source": source, "params": params,
        "status": "queued", "step": "排队中", "progress": 0,
        "clips": [], "error": None, "created": time.time(),
    }
    JOBS[job_id] = job
    if enqueue:
        WORK.put(job)
    return job


def _progress(job: dict, step: str, pct: int) -> None:
    job["step"] = step
    job["progress"] = pct


def _run_job(job: dict) -> None:
    job_dir = Path(job["dir"])
    p = job["params"]
    job["status"] = "running"
    work = job_dir / "work"
    work.mkdir(exist_ok=True)

    _progress(job, "准备视频", 5)
    video = prepare_source(job["source"], work)
    import subprocess
    proc = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "csv=p=0", str(video)], capture_output=True, text=True)
    duration = float(proc.stdout.strip() or 0)

    _progress(job, "提取音频", 15)
    wav = work / "audio.wav"
    extract_audio(video, wav)

    _progress(job, "本地转录中", 30)
    words, _segs, lang = transcribe(wav, model=p["model"],
                                     language=p["lang"] or None,
                                     script=p["script"])
    if not words:
        raise RuntimeError("没有识别到语音，无法切片")
    job["language"] = lang

    _progress(job, "打分选段", 70)
    energy = energy_curve(str(video))
    moments = find_moments(words, energy, duration, count=p["clips"],
                           min_len=p["min_len"], max_len=p["max_len"])

    _progress(job, "渲染竖屏成片", 80)
    clips = []
    for i, m in enumerate(moments, 1):
        _progress(job, f"渲染第 {i}/{len(moments)} 条", 80 + 18 * i // max(len(moments), 1))
        ass_path = work / f"clip_{i}.ass"
        ass_path.write_text(build_ass(words, m.start, m.end), encoding="utf-8")
        clip_path = job_dir / f"clip_{i:02d}_{m.start:.0f}s.mp4"
        render_clip(video, ass_path, m.start, m.end, clip_path)
        srt_path = clip_path.with_suffix(".srt")
        write_srt(words, m.start, m.end, srt_path)
        clips.append({
            "index": i, "title": m.title,
            "start": round(m.start, 2), "end": round(m.end, 2),
            "duration": round(m.end - m.start, 2),
            "score": round(m.score, 3),
            "file": clip_path.name, "srt": srt_path.name, "text": m.text,
        })
    (job_dir / "clips.json").write_text(
        json.dumps(clips, ensure_ascii=False, indent=2), encoding="utf-8")
    job["clips"] = clips
    _progress(job, "完成", 100)
    job["status"] = "done"


@app.get("/", response_class=HTMLResponse)
def index() -> HTMLResponse:
    return HTMLResponse((STATIC_DIR / "index.html").read_text(encoding="utf-8"))


@app.post("/api/jobs")
async def create_job(
    source: str = Form(""),
    clips: int = Form(3),
    min_len: float = Form(30),
    max_len: float = Form(60),
    lang: str = Form(""),
    model: str = Form("base"),
    script: str = Form("hans"),
    file: UploadFile | None = File(None),
):
    if file is not None and file.filename:
        # Save the upload BEFORE queueing: the worker starts the instant
        # the job hits the queue, and would otherwise see source="upload".
        job = _new_job("", {"clips": clips, "min_len": min_len,
                            "max_len": max_len, "lang": lang or None,
                            "model": model, "script": script}, enqueue=False)
        dest = Path(job["dir"]) / "work" / f"upload_{Path(file.filename).name}"
        dest.parent.mkdir(parents=True, exist_ok=True)
        with dest.open("wb") as f:
            while chunk := await file.read(1024 * 1024):
                f.write(chunk)
        job["source"] = str(dest)
        WORK.put(job)
        return {"id": job["id"], "status": job["status"]}
    if not source.strip():
        return {"error": "请粘贴视频链接或上传一个视频文件"}
    job = _new_job(source.strip(), {"clips": clips, "min_len": min_len,
                                    "max_len": max_len, "lang": lang or None,
                                    "model": model, "script": script})
    return {"id": job["id"], "status": job["status"]}


@app.get("/api/jobs/{job_id}")
def get_job(job_id: str):
    job = JOBS.get(job_id)
    if job is None:
        return {"error": "任务不存在"}
    return {k: v for k, v in job.items() if k != "dir"}


@app.get("/api/jobs")
def list_jobs():
    return [{"id": j["id"], "status": j["status"], "source": j["source"],
             "clips": len(j["clips"]), "created": j["created"]}
            for j in sorted(JOBS.values(), key=lambda x: x["created"], reverse=True)]


@app.get("/api/jobs/{job_id}/files/{filename}")
def get_file(job_id: str, filename: str):
    job = JOBS.get(job_id)
    if job is None:
        return {"error": "任务不存在"}
    path = (Path(job["dir"]) / Path(filename).name).resolve()
    if not str(path).startswith(str(Path(job["dir"]).resolve())) or not path.exists():
        return {"error": "文件不存在"}
    return FileResponse(path)


def main() -> None:
    import uvicorn
    ap = argparse.ArgumentParser(prog="clipvert-web", description="ClipVert web UI")
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8000)
    ap.add_argument("--jobs-dir", default="./jobs")
    args = ap.parse_args()
    global JOBS_DIR
    JOBS_DIR = Path(args.jobs_dir).expanduser().resolve()
    JOBS_DIR.mkdir(parents=True, exist_ok=True)
    print(f"ClipVert web UI: http://{args.host}:{args.port}")
    uvicorn.run(app, host=args.host, port=args.port)


if __name__ == "__main__":
    main()
