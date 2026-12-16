# AI Multimodal Summarizer

A multimodal analysis & summarization web application that accepts **Local Videos**, **YouTube URLs**, **Text Paragraphs**, and **Document Files (PDF, DOCX, TXT, MD)**.

## Key Features
- **Multimodal Inputs**:
  - **Video Files** (`.mp4`, `.avi`, `.mov`, `.mkv`, `.webm`)
  - **YouTube URLs** (fetched via `yt-dlp`)
  - **Text Paragraphs** (direct paste in the web UI)
  - **Documents** (`.pdf`, `.docx`, `.txt`, `.md`)
- **10–20 Keyframe Extraction (Video & YouTube Only)**:
  - Uses PySceneDetect + OpenCV to extract 10 to 20 representative keyframes with timestamps and displays them in an interactive gallery with click-to-zoom lightbox.
  - Text paragraphs and PDF/DOCX inputs skip frame extraction and focus purely on text summarization.
- **Vision & Speech Enrichment**:
  - YOLOv8 object recognition on extracted keyframes (`ultralytics`).
  - OpenAI Whisper speech transcription (`openai-whisper` + FFmpeg).
- **AI Synthesis**:
  - Supports **Google Gemini** (`gemini-2.5-flash`) and **OpenAI GPT-4o**, with a local extractive fallback if no API key is set.
- **Modern Dark-Mode Web UI**:
  - Real-time progress bar, Markdown summary report, Copy & Download `.md` actions.

## Installation

### Prerequisites
- Python 3.9+
- FFmpeg installed and available on your system `PATH`

### Setup
```bash
pip install -r requirements.txt
copy .env.example .env
```
Add your `GOOGLE_API_KEY` or `OPENAI_API_KEY` to `.env`.

### Run the Server
```bash
python api_server.py
```
Then open `http://localhost:8000` in your browser.
