# Multimodal Summarizer

A multimodal analysis & summarization web application that accepts **Local Videos**, **YouTube URLs**, **Audio Files**, **Images**, **Text Paragraphs**, and **Document Files (PDF, DOCX, TXT, MD)**.

## Key Features
- **Multimodal Inputs**:
  - **Video Files** (`.mp4`, `.avi`, `.mov`, `.mkv`, `.webm`)
  - **YouTube URLs** (fetched via `yt-dlp`)
  - **Audio Files** (`.mp3`, `.wav`, `.m4a`, `.ogg`, `.flac`, `.aac`, `.wma`)
  - **Image Files** (`.jpg`, `.jpeg`, `.png`, `.webp`, `.bmp`, `.gif`)
  - **Text Paragraphs** (direct paste in the web UI)
  - **Documents** (`.pdf`, `.docx`, `.txt`, `.md`)
- **10–20 Keyframe Extraction (Video & YouTube Only)**:
  - Uses PySceneDetect + OpenCV to extract 10 to 20 representative keyframes with timestamps and displays them in an interactive gallery with click-to-zoom lightbox.
  - Audio, text paragraphs, and PDF/DOCX inputs skip frame extraction.
- **Vision & Speech Enrichment**:
  - YOLOv8 object recognition on extracted keyframes and uploaded images (`ultralytics`).
  - OpenAI Whisper speech transcription (`openai-whisper` + FFmpeg) for videos and audio files.
- **Model Synthesis & Conditional Visualizations**:
  - Supports **Google Gemini** (`gemini-2.5-flash`), **OpenAI GPT-4o**, and **Groq**, with a local extractive fallback if no API key is set.
  - Conditionally renders **Mermaid** diagrams (flowcharts, timelines, sequence diagrams) and **Chart.js** charts (bar, line, pie, doughnut) when structured or quantitative data is present, with **Download SVG** / **Download PNG** actions.
- **Responsive Web UI**:
  - Dark & Light theme toggle, real-time progress bar, Markdown summary report, and Copy / Download `.md` actions.

## Installation

### Prerequisites
- Python 3.9+
- FFmpeg installed and available on your system `PATH`

### Setup
```bash
pip install -r requirements.txt
copy .env.example .env
```
Add your `GROQ_API_KEY`, `GOOGLE_API_KEY`, or `OPENAI_API_KEY` to `.env`.

### Run the Server
```bash
python api_server.py
```
Then open `http://localhost:8000` in your browser.
