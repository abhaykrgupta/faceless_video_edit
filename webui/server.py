"""Local web UI: FastAPI wrapper around core.render.render_video.
Same render engine as make_video.py -- this is just a browser front end for it."""
import os
import threading
import uuid
from datetime import datetime

from fastapi import FastAPI, UploadFile, File, Form
from fastapi.responses import HTMLResponse, JSONResponse, FileResponse
from fastapi.staticfiles import StaticFiles
import soundfile as sf

from core.profiles import list_profiles, load_profile, REPO_ROOT
from core.render import render_video
from core.tts import get_kokoro

APP_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECTS_DIR = os.path.join(REPO_ROOT, "projects")
VOICE_PREVIEW_DIR = os.path.join(REPO_ROOT, "models", "_voice_previews")
os.makedirs(PROJECTS_DIR, exist_ok=True)
os.makedirs(VOICE_PREVIEW_DIR, exist_ok=True)

# Static list of the 54 voices bundled in voices-v1.0.bin (thewh1teagle/kokoro-onnx).
# Avoids loading the Kokoro model just to answer "what voices exist" at page load.
VOICES = [
    "af_alloy", "af_aoede", "af_bella", "af_heart", "af_jessica", "af_kore", "af_nicole",
    "af_nova", "af_river", "af_sarah", "af_sky",
    "am_adam", "am_echo", "am_eric", "am_fenrir", "am_liam", "am_michael", "am_onyx", "am_puck", "am_santa",
    "bf_alice", "bf_emma", "bf_isabella", "bf_lily",
    "bm_daniel", "bm_fable", "bm_george", "bm_lewis",
    "ef_dora", "em_alex", "em_santa",
    "ff_siwis",
    "hf_alpha", "hf_beta", "hm_omega", "hm_psi",
    "if_sara", "im_nicola",
    "jf_alpha", "jf_gongitsune", "jf_nezumi", "jf_tebukuro", "jm_kumo",
    "pf_dora", "pm_alex", "pm_santa",
    "zf_xiaobei", "zf_xiaoni", "zf_xiaoxiao", "zf_xiaoyi", "zm_yunjian", "zm_yunxi", "zm_yunxia", "zm_yunyang",
]

app = FastAPI()
app.mount("/static", StaticFiles(directory=os.path.join(APP_DIR, "static")), name="static")
app.mount("/media/projects", StaticFiles(directory=PROJECTS_DIR), name="projects")

JOBS: dict[str, dict] = {}
JOBS_LOCK = threading.Lock()


def _set_job(job_id, **kwargs):
    with JOBS_LOCK:
        if job_id in JOBS:
            JOBS[job_id].update(kwargs)


@app.get("/", response_class=HTMLResponse)
def index():
    with open(os.path.join(APP_DIR, "static", "index.html"), encoding="utf-8") as f:
        return f.read()


@app.get("/api/profiles")
def api_profiles():
    out = {}
    for name in list_profiles():
        p = load_profile(name)
        voice_en, speed_en = p.voice_for("en")
        voice_hi, speed_hi = p.voice_for("hi")
        out[name] = {
            "voice": {"en": voice_en, "hi": voice_hi},
            "speed": {"en": speed_en, "hi": speed_hi},
            "disclaimer": p.disclaimer,
        }
    return out


@app.get("/api/voices")
def api_voices():
    return {"voices": VOICES}


@app.get("/api/voice_sample/{voice}")
def api_voice_sample(voice: str):
    if voice not in VOICES:
        return JSONResponse({"error": "unknown voice"}, status_code=400)
    path = os.path.join(VOICE_PREVIEW_DIR, f"{voice}.wav")
    if not os.path.isfile(path):
        kokoro = get_kokoro()
        lang = "hi" if voice.startswith("h") else "en-us"
        samples, sr = kokoro.create("This is how I sound.", voice=voice, speed=1.0, lang=lang)
        sf.write(path, samples, sr)
    return FileResponse(path, media_type="audio/wav")


def _new_job_id():
    return datetime.now().strftime("web_%Y%m%d_%H%M%S_") + uuid.uuid4().hex[:4]


def _run_job(job_id, script_text, image_files, profile_name, fmt, lang, voice, speed, hook,
             captions, auto_animation, pace):
    try:
        job_dir = os.path.join(PROJECTS_DIR, job_id)
        images_dir = os.path.join(job_dir, "images")
        os.makedirs(images_dir, exist_ok=True)

        script_path = os.path.join(job_dir, "script.txt")
        with open(script_path, "w", encoding="utf-8") as f:
            f.write(script_text)

        for i, (filename, content) in enumerate(image_files):
            ext = os.path.splitext(filename)[1].lower() or ".png"
            with open(os.path.join(images_dir, f"{i + 1:03d}{ext}"), "wb") as f:
                f.write(content)

        def progress_cb(stage, detail, percent):
            if stage == "warning":
                with JOBS_LOCK:
                    JOBS[job_id].setdefault("warnings", []).append(detail)
            else:
                _set_job(job_id, stage=stage, detail=detail, percent=percent)

        _set_job(job_id, status="running", stage="starting", percent=1, detail="Starting...", warnings=[])

        out_path = render_video(
            script_path=script_path,
            images_dir=images_dir,
            profile_name=profile_name,
            fmt=fmt,
            lang=lang,
            hook_title=hook or None,
            job_dir=job_dir,
            voice_override=voice or None,
            speed_override=speed,
            progress_cb=progress_cb,
            captions=captions,
            auto_animation=auto_animation,
            pace=pace,
        )
        rel = os.path.relpath(out_path, PROJECTS_DIR).replace(os.sep, "/")
        _set_job(job_id, status="done", stage="done", percent=100, detail="Done",
                  video_url=f"/media/projects/{rel}")
    except Exception as e:
        _set_job(job_id, status="error", stage="error", percent=0, detail=str(e), error=str(e))


@app.post("/api/render")
async def api_render(
    script: str = Form(...),
    profile: str = Form(...),
    format: str = Form(...),
    lang: str = Form(...),
    voice: str = Form(""),
    speed: float = Form(1.0),
    hook: str = Form(""),
    captions: bool = Form(True),
    auto_animation: bool = Form(True),
    pace: str = Form("fast"),
    images: list[UploadFile] = File(...),
):
    job_id = _new_job_id()
    image_files = [(img.filename, await img.read()) for img in images]

    with JOBS_LOCK:
        JOBS[job_id] = {"status": "queued", "stage": "queued", "percent": 0, "detail": "Queued"}

    threading.Thread(
        target=_run_job,
        args=(job_id, script, image_files, profile, format, lang, voice, speed, hook,
              captions, auto_animation, pace),
        daemon=True,
    ).start()

    return {"job_id": job_id}


@app.get("/api/jobs/{job_id}")
def api_job_status(job_id: str):
    with JOBS_LOCK:
        job = JOBS.get(job_id)
    if job is None:
        return JSONResponse({"error": "unknown job"}, status_code=404)
    return job


@app.get("/api/recent")
def api_recent():
    items = []
    if os.path.isdir(PROJECTS_DIR):
        for name in os.listdir(PROJECTS_DIR):
            video_path = os.path.join(PROJECTS_DIR, name, "out", "final.mp4")
            if os.path.isfile(video_path):
                items.append({
                    "job": name,
                    "video_url": f"/media/projects/{name}/out/final.mp4",
                    "mtime": os.path.getmtime(video_path),
                })
    items.sort(key=lambda x: x["mtime"], reverse=True)
    return {"recent": items[:20]}
