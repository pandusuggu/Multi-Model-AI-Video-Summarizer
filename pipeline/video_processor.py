"""Video and YouTube processing: download, keyframe extraction (10-20), YOLO, and Whisper."""

from __future__ import annotations

import logging
import subprocess
from collections import Counter
from pathlib import Path
from typing import Any

import config

logger = logging.getLogger(__name__)


def format_timestamp(seconds: float) -> str:
    """Format seconds as MM:SS or HH:MM:SS."""
    total = max(0, int(round(seconds)))
    hrs, rem = divmod(total, 3600)
    mins, secs = divmod(rem, 60)
    if hrs > 0:
        return f"{hrs:02d}:{mins:02d}:{secs:02d}"
    return f"{mins:02d}:{secs:02d}"


def download_youtube_video(url: str, output_dir: Path) -> tuple[Path, dict[str, Any]]:
    """Download a YouTube video using yt-dlp and return (video_path, metadata)."""
    try:
        import yt_dlp
    except ImportError as exc:
        raise RuntimeError(
            "yt-dlp is not installed. Run `pip install -r requirements.txt`."
        ) from exc

    output_dir.mkdir(parents=True, exist_ok=True)
    out_template = str(output_dir / "source_video.%(ext)s")
    base_opts: dict[str, Any] = {
        "outtmpl": out_template,
        "merge_output_format": "mp4",
        "quiet": True,
        "no_warnings": True,
        "noplaylist": True,
        "retries": 3,
        "fragment_retries": 3,
    }

    attempts: list[dict[str, Any]] = [
        {
            **base_opts,
            "format": "bestvideo[height<=720][ext=mp4]+bestaudio[ext=m4a]/best[height<=720][ext=mp4]/best",
        },
        {
            **base_opts,
            "format": "best[height<=720]/18/best",
            "extractor_args": {"youtube": {"player_client": ["android_vr", "web"]}},
        },
    ]

    info: dict[str, Any] = {}
    downloaded_path: Path | None = None
    last_exc: Exception | None = None

    for ydl_opts in attempts:
        try:
            with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                info = ydl.extract_info(url, download=True)
                candidate = Path(ydl.prepare_filename(info))
                if candidate.suffix.lower() != ".mp4":
                    mp4_candidate = candidate.with_suffix(".mp4")
                    if mp4_candidate.exists():
                        candidate = mp4_candidate
                downloaded_path = candidate
                last_exc = None
                break
        except Exception as exc:
            last_exc = exc
            logger.warning("yt-dlp attempt failed (%s); trying fallback options.", exc)

    if last_exc is not None:
        msg = str(last_exc)
        if "403" in msg:
            raise RuntimeError(
                "YouTube blocked the video download (HTTP 403 Forbidden). "
                "Try another YouTube link or upload the video file directly."
            ) from last_exc
        raise RuntimeError(f"YouTube download failed: {msg}") from last_exc

    if downloaded_path is None or not downloaded_path.exists():
        candidates = list(output_dir.glob("source_video.*"))
        if not candidates:
            raise RuntimeError("YouTube download finished but no video file was found.")
        downloaded_path = candidates[0]

    meta = {
        "title": info.get("title") or "YouTube Video",
        "uploader": info.get("uploader") or "",
        "duration": info.get("duration") or 0,
        "webpage_url": info.get("webpage_url") or url,
    }
    return downloaded_path, meta


def _detect_scene_timestamps(video_path: Path) -> list[float]:
    """Use PySceneDetect if available to get midpoint timestamps of detected scenes."""
    try:
        from scenedetect import SceneManager, open_video
        from scenedetect.detectors import ContentDetector

        video = open_video(str(video_path))
        scene_manager = SceneManager()
        scene_manager.add_detector(ContentDetector(threshold=27.0))
        scene_manager.detect_scenes(video)
        scene_list = scene_manager.get_scene_list()
        midpoints = []
        for start_time, end_time in scene_list:
            mid = (start_time.get_seconds() + end_time.get_seconds()) / 2.0
            midpoints.append(mid)
        return midpoints
    except Exception as exc:
        logger.info("Scene detection skipped/unavailable (%s); using uniform sampling.", exc)
        return []


def _select_target_timestamps(
    duration: float, total_frames: int, fps: float, target_count: int, scene_midpoints: list[float]
) -> list[float]:
    """Combine scene midpoints with uniform sampling to produce 10-20 well-spaced timestamps."""
    target_count = max(config.MIN_KEYFRAMES, min(config.MAX_KEYFRAMES, target_count))
    if duration <= 0 or total_frames <= 0 or fps <= 0:
        return [0.0]

    # Cap at available frames if video is extremely short
    max_possible = max(1, min(target_count, total_frames))

    chosen: list[float] = []
    if scene_midpoints:
        if len(scene_midpoints) >= max_possible:
            step = len(scene_midpoints) / max_possible
            chosen = [scene_midpoints[int(i * step)] for i in range(max_possible)]
        else:
            chosen = list(scene_midpoints)

    # Fill remaining slots uniformly across the video duration
    if len(chosen) < max_possible:
        uniform = [
            (duration * (i + 0.5)) / max_possible for i in range(max_possible)
        ]
        min_gap = max(0.25, duration / (max_possible * 2.2))
        for ts in uniform:
            if len(chosen) >= max_possible:
                break
            if all(abs(ts - existing) >= min_gap for existing in chosen):
                chosen.append(ts)

        # Final pad if still short due to gap constraint
        idx = 0
        while len(chosen) < max_possible and idx < len(uniform):
            if uniform[idx] not in chosen:
                chosen.append(uniform[idx])
            idx += 1

    chosen = sorted(set(round(min(max(0.0, t), max(0.0, duration - 0.05)), 2) for t in chosen))
    return chosen[:max_possible]


def extract_keyframes(
    video_path: Path,
    frames_dir: Path,
    job_id: str,
    target_count: int = config.DEFAULT_KEYFRAMES,
) -> list[dict[str, Any]]:
    """Extract 10 to 20 representative keyframe images from a video file."""
    try:
        import cv2
    except ImportError as exc:
        raise RuntimeError(
            "OpenCV (opencv-python) is not installed. Run `pip install -r requirements.txt`."
        ) from exc

    frames_dir.mkdir(parents=True, exist_ok=True)
    cap = cv2.VideoCapture(str(video_path))
    if not cap.isOpened():
        raise RuntimeError(f"Could not open video file: {video_path.name}")

    try:
        fps = cap.get(cv2.CAP_PROP_FPS) or 25.0
        total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
        duration = total_frames / fps if fps > 0 else 0.0

        scene_midpoints = _detect_scene_timestamps(video_path)
        timestamps = _select_target_timestamps(
            duration=duration,
            total_frames=total_frames,
            fps=fps,
            target_count=target_count,
            scene_midpoints=scene_midpoints,
        )

        extracted: list[dict[str, Any]] = []
        for idx, ts in enumerate(timestamps, start=1):
            frame_idx = min(max(0, int(ts * fps)), max(0, total_frames - 1))
            cap.set(cv2.CAP_PROP_POS_FRAMES, frame_idx)
            ok, frame = cap.read()
            if not ok or frame is None:
                continue

            ts_label = format_timestamp(ts).replace(":", "-")
            filename = f"frame_{idx:02d}_{ts_label}.jpg"
            out_path = frames_dir / filename

            # Resize large frames to max 1280px wide for fast UI & LLM upload
            h, w = frame.shape[:2]
            if w > 1280:
                scale = 1280.0 / w
                frame = cv2.resize(frame, (1280, int(h * scale)), interpolation=cv2.INTER_AREA)

            cv2.imwrite(str(out_path), frame, [int(cv2.IMWRITE_JPEG_QUALITY), 88])
            extracted.append(
                {
                    "index": idx,
                    "filename": filename,
                    "path": str(out_path),
                    "url": f"/outputs/{job_id}/frames/{filename}",
                    "timestamp_sec": round(ts, 2),
                    "timestamp_str": format_timestamp(ts),
                }
            )
    finally:
        cap.release()

    if not extracted:
        raise RuntimeError("Failed to extract any keyframes from the video.")

    return extracted


def detect_objects_in_frames(frames: list[dict[str, Any]]) -> dict[str, Any]:
    """Run YOLOv8 object detection on extracted keyframes if ultralytics is available."""
    try:
        from ultralytics import YOLO
    except ImportError:
        return {"available": False, "summary": [], "per_frame": {}}

    try:
        model_path = config.MODELS_DIR / config.YOLO_MODEL
        model = YOLO(str(model_path) if model_path.exists() else config.YOLO_MODEL)

        counts: Counter[str] = Counter()
        per_frame: dict[str, list[str]] = {}

        for frame_info in frames:
            results = model.predict(frame_info["path"], verbose=False, conf=0.35)
            labels: list[str] = []
            for res in results:
                names = res.names
                if res.boxes is not None:
                    for cls_id in res.boxes.cls.tolist():
                        label = names.get(int(cls_id), str(int(cls_id)))
                        labels.append(label)
                        counts[label] += 1
            unique_labels = sorted(set(labels))
            per_frame[frame_info["filename"]] = unique_labels
            frame_info["objects"] = unique_labels

        top_objects = [{"label": k, "count": v} for k, v in counts.most_common(12)]
        return {"available": True, "summary": top_objects, "per_frame": per_frame}
    except Exception as exc:
        logger.warning("YOLO object detection failed: %s", exc)
        return {"available": False, "summary": [], "per_frame": {}, "error": str(exc)}


def transcribe_audio(video_path: Path, work_dir: Path) -> dict[str, Any]:
    """Extract audio with FFmpeg and transcribe using OpenAI Whisper if installed."""
    audio_path = work_dir / "audio.wav"
    cmd = [
        "ffmpeg",
        "-y",
        "-i",
        str(video_path),
        "-vn",
        "-acodec",
        "pcm_s16le",
        "-ar",
        "16000",
        "-ac",
        "1",
        str(audio_path),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0 or not audio_path.exists() or audio_path.stat().st_size < 1024:
        return {"available": False, "text": "", "note": "No audio track detected or FFmpeg audio extraction failed."}

    try:
        import whisper
    except ImportError:
        return {
            "available": False,
            "text": "",
            "note": "openai-whisper is not installed; summary will rely on visual keyframes.",
        }

    try:
        model = whisper.load_model(config.WHISPER_MODEL, download_root=str(config.MODELS_DIR))
        result = model.transcribe(str(audio_path), fp16=False)
        text = (result.get("text") or "").strip()
        return {
            "available": True,
            "text": text,
            "language": result.get("language", "unknown"),
        }
    except Exception as exc:
        logger.warning("Whisper transcription failed: %s", exc)
        return {"available": False, "text": "", "note": f"Transcription skipped: {exc}"}
