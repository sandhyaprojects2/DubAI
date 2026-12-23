"""Local FastAPI bridge for the approved DubAI frontend.

Run using the original project's Python environment:
    python dubai_server.py
"""
from pathlib import Path
import atexit
import importlib.util
import logging
import os
import shutil
import tempfile
import threading
import time
import uuid

from dotenv import load_dotenv
from fastapi import FastAPI, File, Form, Header, HTTPException, UploadFile
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from starlette.concurrency import run_in_threadpool
from starlette.middleware.trustedhost import TrustedHostMiddleware
from dubai_pipeline import run_dubbing

ROOT = Path(__file__).resolve().parent
WEB = ROOT / "dubai_web"
load_dotenv(ROOT / ".env")
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("dubai")
app = FastAPI(title="DubAI local studio", docs_url=None, redoc_url=None, openapi_url=None)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1", "testserver"])

# Mirror original translation.py's supported language choices without importing
# its AI dependencies just to serve the page.
LANGUAGES = {"en":"English","es":"Spanish","fr":"French","de":"German",
             "hi":"Hindi","ja":"Japanese","ko":"Korean","zh":"Chinese (Simplified)",
             "ar":"Arabic","it":"Italian","pt":"Portuguese","ru":"Russian"}
EXTENSIONS = {".mp4",".mov",".avi",".mkv",".webm",".m4v"}
MAX_BYTES = 200 * 1024 * 1024
JOB_TTL = 2 * 60 * 60
job_root = Path(tempfile.mkdtemp(prefix="dubai-jobs-"))
atexit.register(shutil.rmtree, job_root, ignore_errors=True)
jobs = {}
lock = threading.RLock()


def setup_issues():
    issues = []
    for command in ("ffmpeg", "ffprobe"):
        if not shutil.which(command):
            issues.append(f"{command} is missing. Install FFmpeg.")
    for env in ("HF_TOKEN", "ELEVENLABS_API_KEY"):
        if not os.getenv(env):
            issues.append(f"{env} is missing from the environment or .env file.")
    modules = ("audio_utils", "transcription", "translation", "diarization", "voice_cloning", "video_utils")
    for module in modules:
        if not (ROOT / f"{module}.py").is_file():
            issues.append(f"Missing original project file {module}.py.")
    for module in ("streamlit", "faster_whisper", "argostranslate", "pyannote", "pydub", "torch", "numpy", "requests"):
        if importlib.util.find_spec(module) is None:
            issues.append(f"Missing Python dependency: {module}.")
    return issues


def purge_expired():
    now = time.monotonic()
    for job_id, job in list(jobs.items()):
        if job["state"] in {"completed", "failed"} and now - job["updated"] > JOB_TTL:
            shutil.rmtree(job_root / job_id, ignore_errors=True)
            del jobs[job_id]


def update_job(job_id, **changes):
    with lock:
        jobs[job_id].update(changes, updated=time.monotonic())


def worker(job_id, path, target, source):
    directory = job_root / job_id
    try:
        update_job(job_id, state="running", progress=2, message="Starting dubbing")
        result = run_dubbing(path, target, source, directory,
                             lambda pct,msg: update_job(job_id, progress=pct, message=msg))
        update_job(job_id, state="completed", progress=100, message="Dubbed video ready", result=result)
    except ValueError as exc:
        # Expected input and configuration errors from the original pipeline.
        update_job(job_id, state="failed", message=str(exc))
    except Exception:
        logger.exception("Dubbing job failed")
        update_job(job_id, state="failed", message="Dubbing failed. Check the Python terminal for details.")
    finally:
        # Retain only the finished MP4 for preview/download.
        for item in directory.iterdir():
            if item.name != "dubbed_video.mp4" or jobs[job_id]["state"] != "completed":
                if item.is_dir():
                    shutil.rmtree(item, ignore_errors=True)
                else:
                    item.unlink(missing_ok=True)


@app.get("/api/config")
def config():
    issues = setup_issues()
    return {"ready": not issues, "issues": issues, "languages": LANGUAGES,
            "max_duration_seconds": 60, "max_size_mb": MAX_BYTES // (1024 * 1024)}


@app.post("/api/dub", status_code=202)
async def start_dub(video: UploadFile = File(...), target: str = Form(...),
                    source: str = Form("auto"), consent: bool = Form(False),
                    x_dubai_local: str | None = Header(default=None)):
    if x_dubai_local != "1":
        raise HTTPException(403, "Requests must originate from the local DubAI studio.")
    if not consent:
        raise HTTPException(400, "Confirm permission from every speaker before dubbing.")
    if target not in LANGUAGES or (source not in LANGUAGES and source != "auto"):
        raise HTTPException(400, "Select a supported language.")
    extension = Path(video.filename or "").suffix.lower()
    if extension not in EXTENSIONS:
        raise HTTPException(400, "Choose an MP4, MOV, AVI, MKV or WebM video.")
    issues = setup_issues()
    if issues:
        raise HTTPException(503, " ".join(issues))
    with lock:
        purge_expired()
        if any(job["state"] in {"uploading","queued","running"} for job in jobs.values()):
            raise HTTPException(409, "A video is already processing. Wait for that job to finish.")
        job_id = uuid.uuid4().hex
        directory = job_root / job_id
        directory.mkdir()
        jobs[job_id] = {"state":"uploading","progress":0,"message":"Saving uploaded video",
                        "updated":time.monotonic()}
    path = directory / ("input" + extension)
    try:
        size = 0
        with path.open("wb") as file:
            while chunk := await video.read(1024 * 1024):
                size += len(chunk)
                if size > MAX_BYTES:
                    raise HTTPException(413, "Video exceeds the 200 MB upload limit.")
                await run_in_threadpool(file.write, chunk)
        if not size:
            raise HTTPException(400, "The video file is empty.")
        update_job(job_id, state="queued", message="Waiting to start")
        threading.Thread(target=worker, args=(job_id,path,target,source), daemon=False).start()
    except Exception:
        with lock:
            jobs.pop(job_id, None)
        shutil.rmtree(directory, ignore_errors=True)
        raise
    finally:
        await video.close()
    return {"job_id":job_id}


@app.get("/api/jobs/{job_id}")
def job_status(job_id: str):
    with lock:
        purge_expired()
        job = jobs.get(job_id)
        if not job:
            raise HTTPException(404, "Job not found or expired. Upload the video again.")
        data = {key:value for key,value in job.items() if key != "updated"}
        if job["state"] == "completed":
            data["video_url"] = f"/api/jobs/{job_id}/video"
            data["download_url"] = f"/api/jobs/{job_id}/video?download=true"
        return data


@app.get("/api/jobs/{job_id}/video")
def output_video(job_id: str, download: bool = False):
    with lock:
        purge_expired()
        job = jobs.get(job_id)
        if not job or job["state"] != "completed":
            raise HTTPException(404, "Dubbed video is not available.")
        path = job_root / job_id / "dubbed_video.mp4"
        if not path.is_file():
            raise HTTPException(404, "Dubbed video has expired.")
        return FileResponse(path, media_type="video/mp4", filename="dubai_translated.mp4",
                            content_disposition_type="attachment" if download else "inline")


app.mount("/", StaticFiles(directory=WEB, html=True), name="studio")

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="127.0.0.1", port=8000)
