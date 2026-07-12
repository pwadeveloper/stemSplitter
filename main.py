"""FastAPI app: upload an audio file, split it into stems with HTDemucs."""

import io
import os
import sys
import threading
import uuid
import zipfile
from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.responses import StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from demucs_runner import (
    DemucsError,
    MODEL_NAME,
    STEM_NAMES,
    STEMS_DIR,
    separate_stems,
)
from gemini_analyzer import GeminiAnalysisError, analyze_vocals

load_dotenv()

BASE_DIR = Path(__file__).resolve().parent
UPLOADS_DIR = BASE_DIR / "temp_uploads"


def _ensure_gemini_api_key() -> None:
    """First-run setup: prompt for a missing GEMINI_API_KEY and persist it.

    Runs before the app initializes. If the key is absent from both the
    environment and .env, ask for it interactively, save it to .env in the
    project root (appending when the file already exists), and load it into
    the running environment so the server starts fully configured.
    """
    if os.environ.get("GEMINI_API_KEY"):
        return

    # Headless run (no terminal to answer the prompt): warn and continue —
    # separation still works, only song-key detection needs the key.
    if not sys.stdin.isatty():
        print(
            "WARNING: GEMINI_API_KEY is not set. Song-key detection will be "
            "unavailable until you add it to .env.",
            file=sys.stderr,
        )
        return

    try:
        key = input(
            "🔑 GEMINI_API_KEY not found. Please paste your API key from "
            "AI Studio to complete setup: "
        ).strip()
    except (EOFError, KeyboardInterrupt):
        print("\nSkipping — song-key detection will be unavailable.", file=sys.stderr)
        return

    if not key:
        print("No key entered — song-key detection will be unavailable.", file=sys.stderr)
        return

    env_path = BASE_DIR / ".env"
    # Append rather than overwrite so other variables in .env survive; make
    # sure we start on a fresh line if the file lacks a trailing newline.
    prefix = ""
    if env_path.exists():
        existing = env_path.read_text()
        if existing and not existing.endswith("\n"):
            prefix = "\n"
    with env_path.open("a") as env_file:
        env_file.write(f"{prefix}GEMINI_API_KEY={key}\n")

    os.environ["GEMINI_API_KEY"] = key
    print(f"✓ Saved to {env_path} — setup complete.")


_ensure_gemini_api_key()

ALLOWED_EXTENSIONS = {".mp3", ".wav"}
CHUNK_SIZE = 1024 * 1024  # 1 MiB

UPLOADS_DIR.mkdir(parents=True, exist_ok=True)
STEMS_DIR.mkdir(parents=True, exist_ok=True)

app = FastAPI(title="Stem Splitter")

# Serve generated stems over HTTP so the web client's audio players can
# stream them (the JSON responses only contain local disk paths).
app.mount("/stems", StaticFiles(directory=STEMS_DIR), name="stems")


def _save_upload(file: UploadFile) -> Path:
    """Validate an .mp3/.wav upload and stream it to temp_uploads/."""
    if not file.filename:
        raise HTTPException(status_code=400, detail="No filename provided.")

    extension = Path(file.filename).suffix.lower()
    if extension not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported file type '{extension}'. Only .mp3 and .wav are accepted.",
        )

    # Unique prefix avoids collisions between uploads with the same filename.
    saved_name = f"{uuid.uuid4().hex}_{Path(file.filename).stem}{extension}"
    saved_path = UPLOADS_DIR / saved_name

    with saved_path.open("wb") as destination:
        while chunk := file.file.read(CHUNK_SIZE):
            destination.write(chunk)

    return saved_path


@app.post("/separate")
def separate(file: UploadFile = File(...)) -> dict:
    """Accept an .mp3/.wav upload, run Demucs on it, and return stem paths.

    Declared as a sync (def) endpoint so FastAPI runs it in a worker thread,
    letting the blocking Demucs subprocess wait without stalling the event loop.
    Blocks until separation finishes — fine for curl/API use; the web client
    uses /separate-async + /jobs/{id} to avoid proxy timeouts.
    """
    saved_path = _save_upload(file)

    try:
        stems = separate_stems(saved_path, STEMS_DIR)
    except DemucsError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc

    # Keyed by stem name — all six htdemucs_6s sources:
    # vocals, drums, bass, guitar, piano, other.
    return {
        "uploaded_file": str(saved_path),
        "stems": stems,
    }


# In-memory job store for async separation. Fine for a local single-user app;
# jobs are lost on server restart.
_jobs: dict[str, dict] = {}
_jobs_lock = threading.Lock()


def _run_separation_job(job_id: str, saved_path: Path) -> None:
    try:
        stems = separate_stems(saved_path, STEMS_DIR)
        with _jobs_lock:
            _jobs[job_id] = {"status": "done", "stems": stems}
    except DemucsError as exc:
        with _jobs_lock:
            _jobs[job_id] = {"status": "error", "detail": str(exc)}
    except Exception as exc:  # never leave a job stuck in "processing"
        with _jobs_lock:
            _jobs[job_id] = {"status": "error", "detail": f"Unexpected error: {exc}"}


@app.post("/separate-async")
def separate_async(file: UploadFile = File(...)) -> dict:
    """Save the upload, kick off Demucs in a background thread, return a job id.

    Long Demucs runs (minutes for a full song) exceed HTTP proxy timeouts, so
    the web client uses this + GET /jobs/{id} polling instead of /separate.
    """
    saved_path = _save_upload(file)
    job_id = uuid.uuid4().hex
    with _jobs_lock:
        _jobs[job_id] = {"status": "processing"}
    threading.Thread(
        target=_run_separation_job, args=(job_id, saved_path), daemon=True
    ).start()
    return {"job_id": job_id, "uploaded_file": str(saved_path)}


class SeparateLocalRequest(BaseModel):
    file_path: str


@app.post("/separate-local")
def separate_local(request: SeparateLocalRequest) -> dict:
    """Separate an audio file already on this machine's disk (no upload).

    Used by local integrations (e.g. the DaVinci Resolve script) that already
    know the file's absolute path. Returns a job id for /jobs/{id} polling.
    """
    source_path = Path(request.file_path)
    if not source_path.is_file():
        raise HTTPException(status_code=404, detail=f"File not found: {source_path}")
    if source_path.suffix.lower() not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported file type '{source_path.suffix}'. Only .mp3 and .wav are accepted.",
        )

    job_id = uuid.uuid4().hex
    with _jobs_lock:
        _jobs[job_id] = {"status": "processing"}
    threading.Thread(
        target=_run_separation_job, args=(job_id, source_path), daemon=True
    ).start()
    return {"job_id": job_id, "source_file": str(source_path)}


@app.get("/jobs/{job_id}")
def job_status(job_id: str) -> dict:
    with _jobs_lock:
        job = _jobs.get(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail=f"Unknown job: {job_id}")
    return job


@app.get("/export/{folder_name}")
def export_stems(folder_name: str) -> StreamingResponse:
    """Bundle a track's four stems into an in-memory ZIP and stream it down."""
    # folder_name must be a bare directory name — reject any path traversal.
    if folder_name != Path(folder_name).name or folder_name in (".", ".."):
        raise HTTPException(status_code=400, detail="Invalid folder name.")

    track_dir = STEMS_DIR / MODEL_NAME / folder_name
    if not track_dir.is_dir():
        raise HTTPException(status_code=404, detail=f"No stems found for '{folder_name}'.")

    buffer = io.BytesIO()
    # ZIP_STORED: PCM wav data barely deflates, so skip compression and make
    # exports of full-length songs fast.
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_STORED) as archive:
        for stem_name in STEM_NAMES:
            stem_path = track_dir / f"{stem_name}.wav"
            if not stem_path.exists():
                raise HTTPException(
                    status_code=404,
                    detail=f"Stem '{stem_name}.wav' is missing for '{folder_name}'.",
                )
            archive.write(stem_path, arcname=f"{stem_name}.wav")
    buffer.seek(0)

    return StreamingResponse(
        buffer,
        media_type="application/zip",
        headers={
            "Content-Disposition": f'attachment; filename="{folder_name}_stems.zip"'
        },
    )


class AnalyzeVocalsRequest(BaseModel):
    vocals_path: str


def _validated_stem_path(raw_path: str) -> Path:
    """Resolve a client-supplied path and require it to be a real stem file."""
    path = Path(raw_path).resolve()
    # Only allow files that Demucs actually produced — prevents the endpoint
    # from being used to upload arbitrary local files to an external API.
    if not path.is_relative_to(STEMS_DIR):
        raise HTTPException(
            status_code=400,
            detail=f"vocals_path must point inside the stems directory ({STEMS_DIR}).",
        )
    if not path.exists():
        raise HTTPException(status_code=404, detail=f"File not found: {path}")
    return path


@app.post("/analyze-vocals")
def analyze_vocals_endpoint(request: AnalyzeVocalsRequest) -> dict:
    """Send a Demucs stem to Gemini for analysis, blocking until done.

    Kept for curl/API use; the web client uses /analyze-vocals-async +
    /jobs/{id} because a full-song Gemini round trip can outlive proxy
    timeouts.
    """
    stem_path = _validated_stem_path(request.vocals_path)

    try:
        analysis = analyze_vocals(stem_path)
    except GeminiAnalysisError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc

    return {
        "vocals_path": str(stem_path),
        "analysis": analysis,
    }


def _run_analysis_job(job_id: str, stem_path: Path) -> None:
    try:
        analysis = analyze_vocals(stem_path)
        with _jobs_lock:
            _jobs[job_id] = {"status": "done", "analysis": analysis}
    except GeminiAnalysisError as exc:
        with _jobs_lock:
            _jobs[job_id] = {"status": "error", "detail": str(exc)}
    except Exception as exc:  # never leave a job stuck in "processing"
        with _jobs_lock:
            _jobs[job_id] = {"status": "error", "detail": f"Unexpected error: {exc}"}


@app.post("/analyze-vocals-async")
def analyze_vocals_async(request: AnalyzeVocalsRequest) -> dict:
    """Kick off Gemini analysis in a background thread and return a job id."""
    stem_path = _validated_stem_path(request.vocals_path)
    job_id = uuid.uuid4().hex
    with _jobs_lock:
        _jobs[job_id] = {"status": "processing"}
    threading.Thread(
        target=_run_analysis_job, args=(job_id, stem_path), daemon=True
    ).start()
    return {"job_id": job_id}


@app.get("/health")
def health() -> dict:
    return {"status": "ok"}
