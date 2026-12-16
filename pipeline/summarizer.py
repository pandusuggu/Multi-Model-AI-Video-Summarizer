"""Multimodal AI summary generation using Gemini, OpenAI GPT-4o, or local fallback."""

from __future__ import annotations

import base64
import logging
import mimetypes
import re
from pathlib import Path
from typing import Any

import config

logger = logging.getLogger(__name__)


def _pick_provider() -> str:
    if config.LLM_PROVIDER == "gemini" and config.GOOGLE_API_KEY:
        return "gemini"
    if config.LLM_PROVIDER == "openai" and config.OPENAI_API_KEY:
        return "openai"
    if config.LLM_PROVIDER == "groq" and config.GROQ_API_KEY:
        return "groq"
    if config.GOOGLE_API_KEY:
        return "gemini"
    if config.OPENAI_API_KEY:
        return "openai"
    if config.GROQ_API_KEY:
        return "groq"
    return "fallback"


_VISUALIZATION_GUIDANCE = """Conditional Visuals (ONLY include when genuinely helpful—omit visuals entirely for purely narrative/opinion content without clear structure or numbers):
- Processes, workflows, algorithms, cause-and-effect, OR hierarchical/educational topic breakdowns -> include a ```mermaid block using `flowchart TD` or `flowchart LR` (prefer `flowchart TD` with clear nodes and `-->` arrows over `mindmap`).
- Sequential chronological events or interactions -> include a ```mermaid block using `flowchart LR`, `timeline`, or `sequenceDiagram`.
- Explicit quantitative comparisons, benchmarks, stats, or distributions -> include a ```chartjson block containing ONLY valid JSON in this exact schema:
  {
    "type": "bar" | "line" | "pie" | "doughnut",
    "title": "Descriptive Chart Title",
    "labels": ["Label 1", "Label 2"],
    "datasets": [{"label": "Metric Name", "data": [10, 20]}]
  }
- Strict Guardrails:
  1. For `chartjson`, ONLY plot numbers/metrics explicitly present in the source text, transcript, or keyframes; NEVER invent, estimate, or extrapolate numbers.
  2. For `mermaid`, ALWAYS quote node labels containing parentheses, brackets, or special characters (e.g., A["Step 1 (Init)"]) so Mermaid syntax does not break.
  3. If the content is purely narrative or conversational with no clear structure or explicit numbers, do NOT include any ```mermaid or ```chartjson blocks."""


def _build_video_prompt(
    title: str,
    transcript: str,
    objects_summary: list[dict[str, Any]],
    frames: list[dict[str, Any]],
) -> str:
    obj_text = (
        ", ".join(f"{o['label']} ({o['count']}x)" for o in objects_summary)
        if objects_summary
        else "Not available"
    )
    frame_timeline = "\n".join(
        f"- Frame {f['index']} ({f['timestamp_str']}): {f['filename']}"
        + (f" | Objects: {', '.join(f.get('objects', []))}" if f.get("objects") else "")
        for f in frames
    )
    transcript_block = transcript[:18000] if transcript else "(No speech transcript available.)"

    return f"""You are an expert multimodal analyst. Analyze the provided video keyframes, detected objects, and transcript to produce a clear, well-structured Markdown report.

Video Title / Source: {title}
Keyframes Extracted: {len(frames)}
Detected Visual Objects: {obj_text}

Keyframe Timeline:
{frame_timeline}

Speech Transcript:
{transcript_block}

Write the report in Markdown with these sections:
## Executive Summary
(2-4 concise sentences capturing the overall purpose and core message.)

## Key Highlights & Takeaways
(5-8 bullet points covering the most important ideas, events, or visual demonstrations.)

## Visual & Scene Breakdown
(Walk through what happens across the extracted keyframes and timestamps.)

## Actionable Insights / Conclusion
(Practical takeaways, next steps, or final conclusion.)

{_VISUALIZATION_GUIDANCE}
"""


def _build_image_prompt(
    title: str,
    objects_summary: list[dict[str, Any]],
    meta: dict[str, Any],
) -> str:
    obj_text = (
        ", ".join(f"{o['label']} ({o['count']}x)" for o in objects_summary)
        if objects_summary
        else "None detected"
    )
    dimensions = meta.get("dimensions", "Unknown")
    img_format = meta.get("format", "Unknown")

    return f"""You are an expert multimodal visual analyst. Analyze the provided image, its metadata, and detected objects to produce a clear, well-structured Markdown summary report.

Image Name: {title}
Dimensions: {dimensions}
Format: {img_format}
Detected Visual Objects (YOLOv8): {obj_text}

Write the report in Markdown with these sections:
## Executive Summary
(2-4 concise sentences describing what the image shows and its main subject or purpose.)

## Visual Details & Composition
(Describe the key subjects, setting, colors, text/labels if visible, and spatial layout.)

## Detected Objects & Elements
(Summarize the prominent objects, people, or elements present in the image.)

## Key Takeaways / Context
(Notable observations, potential use case, or concluding insights.)

{_VISUALIZATION_GUIDANCE}
"""


def _guess_mime_type(path_obj: Path) -> str:
    mime_type, _ = mimetypes.guess_type(str(path_obj))
    if mime_type and mime_type.startswith("image/"):
        return mime_type
    return "image/jpeg"


def _build_text_prompt(source_label: str, text_content: str, meta: dict[str, Any]) -> str:
    truncated = text_content[:30000]
    return f"""You are an expert research and document analyst. Analyze the provided text and produce a clear, well-structured Markdown summary report.

Source: {source_label}
Word Count: {meta.get('word_count', 'N/A')}

Content:
{truncated}

Write the report in Markdown with these sections:
## Executive Summary
(2-4 concise sentences capturing the core thesis and purpose.)

## Key Points & Takeaways
(5-8 bullet points with the most important facts, arguments, or findings.)

## Detailed Section Breakdown
(Structured breakdown of the main themes, topics, or sections.)

## Action Items & Conclusion
(Key conclusions, recommendations, or open questions.)

{_VISUALIZATION_GUIDANCE}
"""


def _summarize_with_gemini(prompt: str, frame_paths: list[str] | None = None) -> str:
    """Call Google Gemini (supports both google-genai and legacy google-generativeai)."""
    image_bytes_list: list[bytes] = []
    if frame_paths:
        for p in frame_paths[:20]:
            path_obj = Path(p)
            if path_obj.exists():
                image_bytes_list.append((path_obj.read_bytes(), _guess_mime_type(path_obj)))

    # Prefer the modern google-genai SDK
    try:
        from google import genai
        from google.genai import types

        client = genai.Client(api_key=config.GOOGLE_API_KEY)
        contents: list[Any] = [prompt]
        for img_bytes, mime_type in image_bytes_list:
            contents.append(types.Part.from_bytes(data=img_bytes, mime_type=mime_type))

        response = client.models.generate_content(
            model=config.GEMINI_MODEL,
            contents=contents,
        )
        if getattr(response, "text", None):
            return response.text.strip()
    except ImportError:
        pass

    # Fallback to google-generativeai if installed
    import google.generativeai as genai_legacy
    from PIL import Image

    genai_legacy.configure(api_key=config.GOOGLE_API_KEY)
    model = genai_legacy.GenerativeModel(config.GEMINI_MODEL)
    parts: list[Any] = [prompt]
    if frame_paths:
        for p in frame_paths[:20]:
            if Path(p).exists():
                parts.append(Image.open(p))
    response = model.generate_content(parts)
    return (response.text or "").strip()


def _summarize_with_openai(prompt: str, frame_paths: list[str] | None = None) -> str:
    """Call OpenAI GPT-4o (with vision frames when provided)."""
    from openai import OpenAI

    client = OpenAI(
        api_key=config.OPENAI_API_KEY,
        default_headers={"Accept-Encoding": "gzip, deflate"},
    )
    content: list[dict[str, Any]] = [{"type": "text", "text": prompt}]

    if frame_paths:
        for p in frame_paths[:16]:
            path_obj = Path(p)
            if path_obj.exists():
                b64 = base64.b64encode(path_obj.read_bytes()).decode("ascii")
                mime_type = _guess_mime_type(path_obj)
                content.append(
                    {
                        "type": "image_url",
                        "image_url": {
                            "url": f"data:{mime_type};base64,{b64}",
                            "detail": "low",
                        },
                    }
                )

    resp = client.chat.completions.create(
        model=config.OPENAI_MODEL,
        messages=[{"role": "user", "content": content}],
        temperature=0.3,
    )
    return (resp.choices[0].message.content or "").strip()


def _summarize_with_groq(prompt: str, frame_paths: list[str] | None = None) -> tuple[str, str]:
    """Call Groq via its OpenAI-compatible API (uses vision model when frames are present)."""
    from openai import NotFoundError, OpenAI

    client = OpenAI(
        api_key=config.GROQ_API_KEY,
        base_url="https://api.groq.com/openai/v1",
        default_headers={"Accept-Encoding": "gzip, deflate"},
    )

    # Groq vision models accept up to 5 images per request
    if frame_paths:
        sampled_paths = frame_paths[:5]
        content: list[dict[str, Any]] = [{"type": "text", "text": prompt}]
        for p in sampled_paths:
            path_obj = Path(p)
            if path_obj.exists():
                b64 = base64.b64encode(path_obj.read_bytes()).decode("ascii")
                mime_type = _guess_mime_type(path_obj)
                content.append(
                    {
                        "type": "image_url",
                        "image_url": {"url": f"data:{mime_type};base64,{b64}"},
                    }
                )
        try:
            resp = client.chat.completions.create(
                model=config.GROQ_VISION_MODEL,
                messages=[{"role": "user", "content": content}],
                temperature=0.3,
            )
            return config.GROQ_VISION_MODEL, (resp.choices[0].message.content or "").strip()
        except NotFoundError:
            logger.warning(
                "Groq vision model '%s' not available; falling back to text model.",
                config.GROQ_VISION_MODEL,
            )

    candidate_models = [
        config.GROQ_MODEL,
        "openai/gpt-oss-120b",
        "openai/gpt-oss-20b",
        "qwen/qwen3.8-27b",
    ]
    seen: set[str] = set()
    last_exc: Exception | None = None
    for model_name in candidate_models:
        if not model_name or model_name in seen:
            continue
        seen.add(model_name)
        try:
            resp = client.chat.completions.create(
                model=model_name,
                messages=[{"role": "user", "content": prompt}],
                temperature=0.3,
            )
            return model_name, (resp.choices[0].message.content or "").strip()
        except NotFoundError as exc:
            last_exc = exc
            logger.warning("Groq model '%s' not found; trying next fallback.", model_name)

    if last_exc is not None:
        raise last_exc
    raise RuntimeError("No Groq model candidates available.")


def _local_extractive_fallback(
    mode: str,
    title: str,
    text_or_transcript: str,
    frames: list[dict[str, Any]] | None = None,
    objects_summary: list[dict[str, Any]] | None = None,
) -> str:
    """Provide a deterministic summary when no LLM API key is configured."""
    sentences = [
        s.strip()
        for s in re.split(r"(?<=[.!?])\s+", text_or_transcript.strip())
        if len(s.strip()) > 20
    ]
    top_sentences = sentences[:6]
    bullets = "\n".join(f"- {s}" for s in top_sentences) if top_sentences else "- No textual sentences available."

    if mode == "image":
        summary_detail = "Analyzed the uploaded image using local object detection."
    elif frames:
        summary_detail = f"Extracted **{len(frames)} keyframes** for visual inspection."
    else:
        summary_detail = f"Analyzed **{len(text_or_transcript.split())} words** of text."

    lines = [
        "> **Local Summary Mode:** No `GOOGLE_API_KEY` or `OPENAI_API_KEY` was detected in `.env`. Showing an extractive preview. Add an API key in `.env` for full AI synthesis.",
        "",
        "## Executive Summary",
        f"Processed **{title}** (`{mode}` input). {summary_detail}",
    ]
    if mode != "image":
        lines.extend(["", "## Key Excerpts", bullets])

    if objects_summary:
        obj_str = ", ".join(f"{o['label']} ({o['count']}x)" for o in objects_summary)
        lines.extend(["", "## Detected Visual Objects", f"- {obj_str}"])
        if len(objects_summary) >= 2:
            import json

            chart_payload = {
                "type": "bar",
                "title": "Detected Visual Object Frequencies",
                "labels": [o["label"] for o in objects_summary],
                "datasets": [
                    {
                        "label": "Detections",
                        "data": [o["count"] for o in objects_summary],
                    }
                ],
            }
            lines.extend(["", "```chartjson", json.dumps(chart_payload, indent=2), "```"])

    return "\n".join(lines)


def generate_summary(
    mode: str,
    title: str,
    text_content: str = "",
    frames: list[dict[str, Any]] | None = None,
    objects_summary: list[dict[str, Any]] | None = None,
    meta: dict[str, Any] | None = None,
) -> dict[str, str]:
    """Generate a Markdown summary using Gemini, OpenAI, or local fallback."""
    frames = frames or []
    objects_summary = objects_summary or []
    meta = meta or {}

    is_visual = mode in {"video", "youtube", "image"}
    if mode == "image":
        prompt = _build_image_prompt(title, objects_summary, meta)
    elif is_visual:
        prompt = _build_video_prompt(title, text_content, objects_summary, frames)
    else:
        prompt = _build_text_prompt(title, text_content, meta)
    frame_paths = [f["path"] for f in frames] if is_visual else None

    provider = _pick_provider()
    if provider == "gemini":
        try:
            md = _summarize_with_gemini(prompt, frame_paths=frame_paths)
            return {"provider": f"Gemini ({config.GEMINI_MODEL})", "markdown": md}
        except Exception as exc:
            logger.exception("Gemini summarization failed: %s", exc)
    elif provider == "openai":
        try:
            md = _summarize_with_openai(prompt, frame_paths=frame_paths)
            return {"provider": f"OpenAI ({config.OPENAI_MODEL})", "markdown": md}
        except Exception as exc:
            logger.exception("OpenAI summarization failed: %s", exc)
    elif provider == "groq":
        try:
            used_model, md = _summarize_with_groq(prompt, frame_paths=frame_paths)
            return {"provider": f"Groq ({used_model})", "markdown": md}
        except Exception as exc:
            logger.exception("Groq summarization failed: %s", exc)

    md = _local_extractive_fallback(
        mode=mode,
        title=title,
        text_or_transcript=text_content,
        frames=frames if is_visual else None,
        objects_summary=objects_summary if is_visual else None,
    )
    return {"provider": "Local Extractive Fallback", "markdown": md}
