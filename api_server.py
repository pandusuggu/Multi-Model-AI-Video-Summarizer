"""FastAPI server for the Multimodal AI Summarizer."""

from __future__ import annotations

import logging
import os
import shutil

os.environ.setdefault("KMP_DUPLICATE_LIB_OK", "TRUE")
import threading
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any, Optional

import uvicorn
from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

import config
from pipeline.document_processor import clean_text_input, extract_text_from_file
from pipeline.summarizer import generate_summary
from pipeline.video_processor import (
    detect_objects_in_frames,
    download_youtube_video,
    extract_keyframes,
    transcribe_audio,
)

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)

app = FastAPI(title="AI Multimodal Summarizer", version="2.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.mount("/outputs", StaticFiles(directory=str(config.OUTPUTS_DIR)), name="outputs")
if config.UI_DIR.exists():
    app.mount("/ui", StaticFiles(directory=str(config.UI_DIR)), name="ui")

executor = ThreadPoolExecutor(max_workers=2)
jobs_lock = threading.Lock()
jobs: dict[str, dict[str, Any]] = {}


def _update_job(job_id: str, **fields: Any) -> None:
    with jobs_lock:
        if job_id in jobs:
            jobs[job_id].update(fields)


def _process_video_job(
    job_id: str,
    input_type: str,
    frame_count: int,
    video_path: Optional[Path] = None,
    youtube_url: Optional[str] = None,
    original_name: str = "Video",
) -> None:
    job_dir = config.OUTPUTS_DIR / job_id
    frames_dir = job_dir / "frames"
    job_dir.mkdir(parents=True, exist_ok=True)
    source_meta: dict[str, Any] = {}

    try:
        if input_type == "youtube":
            _update_job(job_id, status="processing", progress=12, step="Downloading YouTube video...")
            video_path, source_meta = download_youtube_video(youtube_url or "", job_dir)
            title = source_meta.get("title") or youtube_url or "YouTube Video"
        else:
            title = original_name

        if video_path is None or not video_path.exists():
            raise RuntimeError("Video file is missing.")

        _update_job(job_id, progress=35, step=f"Extracting {frame_count} keyframes...")
        frames = extract_keyframes(
            video_path=video_path,
            frames_dir=frames_dir,
            job_id=job_id,
            target_count=frame_count,
        )

        _update_job(job_id, progress=55, step="Running object recognition (YOLOv8)...")
        objects_info = detect_objects_in_frames(frames)

        _update_job(job_id, progress=72, step="Transcribing speech audio (Whisper)...")
        transcript_info = transcribe_audio(video_path=video_path, work_dir=job_dir)

        _update_job(job_id, progress=88, step="Generating multimodal model summary...")
        summary_info = generate_summary(
            mode=input_type,
            title=title,
            text_content=transcript_info.get("text", ""),
            frames=frames,
            objects_summary=objects_info.get("summary", []),
            meta=source_meta,
        )

        # Strip absolute filesystem paths before returning to browser
        public_frames = [
            {
                "index": f["index"],
                "filename": f["filename"],
                "url": f["url"],
                "timestamp_sec": f["timestamp_sec"],
                "timestamp_str": f["timestamp_str"],
                "objects": f.get("objects", []),
            }
            for f in frames
        ]

        result = {
            "input_type": input_type,
            "title": title,
            "has_frames": True,
            "frame_count": len(public_frames),
            "frames": public_frames,
            "objects": objects_info.get("summary", []),
            "transcript": transcript_info.get("text", ""),
            "transcript_note": transcript_info.get("note", ""),
            "summary_markdown": summary_info["markdown"],
            "provider": summary_info["provider"],
            "meta": source_meta,
        }
        _update_job(job_id, status="completed", progress=100, step="Complete", result=result)
    except Exception as exc:
        logger.exception("Video job %s failed: %s", job_id, exc)
        _update_job(job_id, status="failed", progress=100, step="Failed", error=str(exc))


def _process_text_job(
    job_id: str,
    input_type: str,
    title: str,
    raw_text: Optional[str] = None,
    doc_path: Optional[Path] = None,
) -> None:
    """Process text paragraphs or PDF/DOCX/TXT documents without extracting keyframes."""
    try:
        _update_job(job_id, status="processing", progress=25, step="Extracting text content...")
        if input_type == "document" and doc_path is not None:
            cleaned_text, meta = extract_text_from_file(doc_path)
        else:
            cleaned_text, meta = clean_text_input(raw_text or "")

        _update_job(job_id, progress=70, step="Generating model summary...")
        summary_info = generate_summary(
            mode=input_type,
            title=title,
            text_content=cleaned_text,
            frames=None,
            objects_summary=None,
            meta=meta,
        )

        result = {
            "input_type": input_type,
            "title": title,
            "has_frames": False,
            "frame_count": 0,
            "frames": [],
            "objects": [],
            "transcript": "",
            "summary_markdown": summary_info["markdown"],
            "provider": summary_info["provider"],
            "meta": meta,
        }
        _update_job(job_id, status="completed", progress=100, step="Complete", result=result)
    except Exception as exc:
        logger.exception("Text/doc job %s failed: %s", job_id, exc)
        _update_job(job_id, status="failed", progress=100, step="Failed", error=str(exc))


def _process_image_job(job_id: str, title: str, image_path: Path) -> None:
    """Process an uploaded image: inspect metadata, run YOLOv8 objects, and summarize."""
    try:
        from PIL import Image

        _update_job(job_id, status="processing", progress=25, step="Inspecting image...")
        with Image.open(image_path) as img:
            width, height = img.size
            img_format = img.format or image_path.suffix.lstrip(".").upper()
        meta: dict[str, Any] = {
            "dimensions": f"{width}x{height}",
            "format": img_format,
        }

        frame_entry = [
            {
                "index": 1,
                "filename": image_path.name,
                "path": str(image_path),
                "url": f"/outputs/{job_id}/{image_path.name}",
                "timestamp_sec": 0.0,
                "timestamp_str": "Image",
            }
        ]

        _update_job(job_id, progress=55, step="Running object recognition (YOLOv8)...")
        objects_info = detect_objects_in_frames(frame_entry)

        _update_job(job_id, progress=80, step="Generating model summary...")
        summary_info = generate_summary(
            mode="image",
            title=title,
            frames=frame_entry,
            objects_summary=objects_info.get("summary", []),
            meta=meta,
        )

        result = {
            "input_type": "image",
            "title": title,
            "has_frames": False,
            "frame_count": 0,
            "frames": [],
            "image_url": f"/outputs/{job_id}/{image_path.name}",
            "objects": objects_info.get("summary", []),
            "transcript": "",
            "summary_markdown": summary_info["markdown"],
            "provider": summary_info["provider"],
            "meta": meta,
        }
        _update_job(job_id, status="completed", progress=100, step="Complete", result=result)
    except Exception as exc:
        logger.exception("Image job %s failed: %s", job_id, exc)
        _update_job(job_id, status="failed", progress=100, step="Failed", error=str(exc))


def _process_audio_job(job_id: str, title: str, audio_path: Path) -> None:
    """Process an uploaded audio file: transcribe speech and summarize."""
    job_dir = config.OUTPUTS_DIR / job_id
    job_dir.mkdir(parents=True, exist_ok=True)
    try:
        _update_job(job_id, status="processing", progress=30, step="Transcribing speech audio (Whisper)...")
        transcript_info = transcribe_audio(video_path=audio_path, work_dir=job_dir)
        transcript_text = (transcript_info.get("text") or "").strip()
        if not transcript_text:
            raise RuntimeError(
                transcript_info.get("note") or "No speech could be transcribed from the audio file."
            )

        meta: dict[str, Any] = {
            "word_count": len(transcript_text.split()),
            "language": transcript_info.get("language", "unknown"),
        }

        _update_job(job_id, progress=75, step="Generating model summary...")
        summary_info = generate_summary(
            mode="audio",
            title=title,
            text_content=transcript_text,
            meta=meta,
        )

        result = {
            "input_type": "audio",
            "title": title,
            "has_frames": False,
            "frame_count": 0,
            "frames": [],
            "objects": [],
            "transcript": transcript_text,
            "transcript_note": transcript_info.get("note", ""),
            "summary_markdown": summary_info["markdown"],
            "provider": summary_info["provider"],
            "meta": meta,
        }
        _update_job(job_id, status="completed", progress=100, step="Complete", result=result)
    except Exception as exc:
        logger.exception("Audio job %s failed: %s", job_id, exc)
        _update_job(job_id, status="failed", progress=100, step="Failed", error=str(exc))


@app.get("/")
async def serve_index() -> FileResponse:
    index_path = config.UI_DIR / "index.html"
    if not index_path.exists():
        raise HTTPException(status_code=404, detail="UI not found.")
    return FileResponse(str(index_path))


@app.get("/api/health")
async def health_check() -> dict[str, Any]:
    return {
        "status": "ok",
        "ffmpeg_available": shutil.which("ffmpeg") is not None,
        "gemini_configured": bool(config.GOOGLE_API_KEY),
        "openai_configured": bool(config.OPENAI_API_KEY),
        "groq_configured": bool(config.GROQ_API_KEY),
    }


@app.post("/api/analyze")
async def analyze(
    input_type: str = Form(...),
    youtube_url: Optional[str] = Form(None),
    text_content: Optional[str] = Form(None),
    frame_count: int = Form(config.DEFAULT_KEYFRAMES),
    file: Optional[UploadFile] = File(None),
) -> dict[str, str]:
    input_type = input_type.strip().lower()
    if input_type not in {"video", "youtube", "audio", "text", "document", "image"}:
        raise HTTPException(
            status_code=400,
            detail="Invalid input_type. Use video, youtube, audio, text, document, or image.",
        )

    clamped_frames = max(config.MIN_KEYFRAMES, min(config.MAX_KEYFRAMES, frame_count))
    job_id = uuid.uuid4().hex[:12]
    job_dir = config.OUTPUTS_DIR / job_id
    job_dir.mkdir(parents=True, exist_ok=True)

    with jobs_lock:
        jobs[job_id] = {
            "job_id": job_id,
            "status": "queued",
            "progress": 5,
            "step": "Queued...",
            "result": None,
            "error": None,
        }

    if input_type == "youtube":
        if not youtube_url or not youtube_url.strip():
            raise HTTPException(status_code=400, detail="Please provide a valid YouTube URL.")
        executor.submit(
            _process_video_job,
            job_id,
            "youtube",
            clamped_frames,
            None,
            youtube_url.strip(),
            "YouTube Video",
        )
    elif input_type == "video":
        if file is None or not file.filename:
            raise HTTPException(status_code=400, detail="Please upload a video file.")
        ext = Path(file.filename).suffix.lower()
        if ext not in config.ALLOWED_VIDEO_EXTENSIONS:
            raise HTTPException(
                status_code=400,
                detail=f"Unsupported video format '{ext}'. Allowed: {', '.join(sorted(config.ALLOWED_VIDEO_EXTENSIONS))}",
            )
        dest = job_dir / f"upload{ext}"
        with dest.open("wb") as out:
            shutil.copyfileobj(file.file, out)
        executor.submit(
            _process_video_job,
            job_id,
            "video",
            clamped_frames,
            dest,
            None,
            file.filename,
        )
    elif input_type == "document":
        if file is None or not file.filename:
            raise HTTPException(status_code=400, detail="Please upload a PDF, DOCX, TXT, or MD file.")
        ext = Path(file.filename).suffix.lower()
        if ext not in config.ALLOWED_DOC_EXTENSIONS:
            raise HTTPException(
                status_code=400,
                detail=f"Unsupported document format '{ext}'. Allowed: {', '.join(sorted(config.ALLOWED_DOC_EXTENSIONS))}",
            )
        dest = job_dir / f"document{ext}"
        with dest.open("wb") as out:
            shutil.copyfileobj(file.file, out)
        executor.submit(
            _process_text_job,
            job_id,
            "document",
            file.filename,
            None,
            dest,
        )
    elif input_type == "image":
        if file is None or not file.filename:
            raise HTTPException(status_code=400, detail="Please upload an image file (JPG, PNG, WEBP, BMP, or GIF).")
        ext = Path(file.filename).suffix.lower()
        if ext not in config.ALLOWED_IMAGE_EXTENSIONS:
            raise HTTPException(
                status_code=400,
                detail=f"Unsupported image format '{ext}'. Allowed: {', '.join(sorted(config.ALLOWED_IMAGE_EXTENSIONS))}",
            )
        dest = job_dir / f"image{ext}"
        with dest.open("wb") as out:
            shutil.copyfileobj(file.file, out)
        executor.submit(
            _process_image_job,
            job_id,
            file.filename,
            dest,
        )
    elif input_type == "audio":
        if file is None or not file.filename:
            raise HTTPException(
                status_code=400,
                detail="Please upload an audio file (MP3, WAV, M4A, OGG, FLAC, AAC, or WMA).",
            )
        ext = Path(file.filename).suffix.lower()
        if ext not in config.ALLOWED_AUDIO_EXTENSIONS:
            raise HTTPException(
                status_code=400,
                detail=f"Unsupported audio format '{ext}'. Allowed: {', '.join(sorted(config.ALLOWED_AUDIO_EXTENSIONS))}",
            )
        dest = job_dir / f"upload{ext}"
        with dest.open("wb") as out:
            shutil.copyfileobj(file.file, out)
        executor.submit(
            _process_audio_job,
            job_id,
            file.filename,
            dest,
        )
    else:  # text
        if not text_content or not text_content.strip():
            raise HTTPException(status_code=400, detail="Please enter text paragraphs to summarize.")
        executor.submit(
            _process_text_job,
            job_id,
            "text",
            "Text Paragraph Input",
            text_content,
            None,
        )

    return {"job_id": job_id}


@app.get("/api/status/{job_id}")
async def get_status(job_id: str) -> dict[str, Any]:
    with jobs_lock:
        job = jobs.get(job_id)
        if not job:
            raise HTTPException(status_code=404, detail="Job not found.")
        return job


if __name__ == "__main__":
    uvicorn.run("api_server:app", host="0.0.0.0", port=8000, reload=False)
