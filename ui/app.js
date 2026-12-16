const API_BASE = window.location.protocol === "file:" ? "http://localhost:8000" : "";

let activeType = "video";
let currentMarkdown = "";
let currentTitle = "summary";
let pollTimer = null;

const tabs = document.querySelectorAll(".tab");
const panes = document.querySelectorAll(".tab-pane");
const frameControl = document.getElementById("frameControl");
const frameCountInput = document.getElementById("frameCount");
const frameCountValue = document.getElementById("frameCountValue");
const analyzeForm = document.getElementById("analyzeForm");
const analyzeBtn = document.getElementById("analyzeBtn");

const videoFile = document.getElementById("videoFile");
const videoDropzone = document.getElementById("videoDropzone");
const videoFileLabel = document.getElementById("videoFileLabel");

const docFile = document.getElementById("docFile");
const docDropzone = document.getElementById("docDropzone");
const docFileLabel = document.getElementById("docFileLabel");

const imageFile = document.getElementById("imageFile");
const imageDropzone = document.getElementById("imageDropzone");
const imageFileLabel = document.getElementById("imageFileLabel");

const youtubeUrl = document.getElementById("youtubeUrl");
const textContent = document.getElementById("textContent");
const wordCounter = document.getElementById("wordCounter");

const progressBox = document.getElementById("progressBox");
const progressStep = document.getElementById("progressStep");
const progressPct = document.getElementById("progressPct");
const progressFill = document.getElementById("progressFill");
const errorBox = document.getElementById("errorBox");

const resultsSection = document.getElementById("resultsSection");
const resultTitle = document.getElementById("resultTitle");
const metaPills = document.getElementById("metaPills");
const summaryContent = document.getElementById("summaryContent");

const framesCard = document.getElementById("framesCard");
const framesTitle = document.getElementById("framesTitle");
const framesSubtitle = document.getElementById("framesSubtitle");
const framesGrid = document.getElementById("framesGrid");

const videoExtrasCard = document.getElementById("videoExtrasCard");
const objectsSection = document.getElementById("objectsSection");
const objectsList = document.getElementById("objectsList");
const transcriptSection = document.getElementById("transcriptSection");
const transcriptText = document.getElementById("transcriptText");

const lightbox = document.getElementById("lightbox");
const lightboxImg = document.getElementById("lightboxImg");
const lightboxCaption = document.getElementById("lightboxCaption");
const lightboxClose = document.getElementById("lightboxClose");

// Health check
async function loadHealth() {
  try {
    const res = await fetch(`${API_BASE}/api/health`);
    if (!res.ok) return;
    const data = await res.json();
    const container = document.getElementById("healthBadges");
    const badges = [];
    badges.push(
      data.ffmpeg_available
        ? `<span class="badge ok">FFmpeg Ready</span>`
        : `<span class="badge warn">FFmpeg Missing</span>`
    );
    if (data.gemini_configured) {
      badges.push(`<span class="badge ok">Gemini Configured</span>`);
    } else if (data.openai_configured) {
      badges.push(`<span class="badge ok">OpenAI Configured</span>`);
    } else if (data.groq_configured) {
      badges.push(`<span class="badge ok">Groq Configured</span>`);
    } else {
      badges.push(`<span class="badge warn">No LLM Key (Local Mode)</span>`);
    }
    container.innerHTML = badges.join("");
  } catch {
    // Ignore if server not yet reachable
  }
}
loadHealth();

// Tab switching
tabs.forEach((tab) => {
  tab.addEventListener("click", () => {
    activeType = tab.dataset.type;
    tabs.forEach((t) => t.classList.remove("active"));
    tab.classList.add("active");

    panes.forEach((p) => p.classList.remove("active"));
    document.getElementById(`pane-${activeType}`).classList.add("active");

    // Keyframes slider is only relevant for video & youtube
    if (activeType === "video" || activeType === "youtube") {
      frameControl.classList.remove("hidden");
    } else {
      frameControl.classList.add("hidden");
    }
    hideError();
  });
});

frameCountInput.addEventListener("input", () => {
  frameCountValue.textContent = `${frameCountInput.value} frames`;
});

textContent.addEventListener("input", () => {
  const words = textContent.value.trim() ? textContent.value.trim().split(/\s+/).length : 0;
  wordCounter.textContent = `${words} words`;
});

function setupDropzone(dropzone, input, labelEl, defaultText) {
  input.addEventListener("change", () => {
    labelEl.textContent = input.files[0] ? input.files[0].name : defaultText;
  });

  ["dragenter", "dragover"].forEach((evt) => {
    dropzone.addEventListener(evt, (e) => {
      e.preventDefault();
      dropzone.classList.add("dragover");
    });
  });

  ["dragleave", "drop"].forEach((evt) => {
    dropzone.addEventListener(evt, (e) => {
      e.preventDefault();
      dropzone.classList.remove("dragover");
    });
  });

  dropzone.addEventListener("drop", (e) => {
    if (e.dataTransfer.files && e.dataTransfer.files.length > 0) {
      input.files = e.dataTransfer.files;
      labelEl.textContent = e.dataTransfer.files[0].name;
    }
  });
}

setupDropzone(videoDropzone, videoFile, videoFileLabel, "Drag & drop a video here, or click to browse");
setupDropzone(docDropzone, docFile, docFileLabel, "Drag & drop a document here, or click to browse");
setupDropzone(imageDropzone, imageFile, imageFileLabel, "Drag & drop an image here, or click to browse");

function showError(msg) {
  errorBox.textContent = msg;
  errorBox.classList.remove("hidden");
}

function hideError() {
  errorBox.classList.add("hidden");
  errorBox.textContent = "";
}

function escapeHtml(str) {
  return str
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;");
}

// Lightweight Markdown -> HTML renderer
function renderMarkdown(md) {
  const lines = escapeHtml(md || "").split("\n");
  let html = "";
  let inList = false;

  for (const line of lines) {
    const trimmed = line.trim();
    if (!trimmed) {
      if (inList) {
        html += "</ul>";
        inList = false;
      }
      continue;
    }
    if (trimmed.startsWith("### ")) {
      if (inList) { html += "</ul>"; inList = false; }
      html += `<h3>${formatInline(trimmed.slice(4))}</h3>`;
    } else if (trimmed.startsWith("## ")) {
      if (inList) { html += "</ul>"; inList = false; }
      html += `<h2>${formatInline(trimmed.slice(3))}</h2>`;
    } else if (trimmed.startsWith("# ")) {
      if (inList) { html += "</ul>"; inList = false; }
      html += `<h2>${formatInline(trimmed.slice(2))}</h2>`;
    } else if (trimmed.startsWith("&gt; ")) {
      if (inList) { html += "</ul>"; inList = false; }
      html += `<blockquote>${formatInline(trimmed.slice(5))}</blockquote>`;
    } else if (trimmed.startsWith("- ") || trimmed.startsWith("* ")) {
      if (!inList) {
        html += "<ul>";
        inList = true;
      }
      html += `<li>${formatInline(trimmed.slice(2))}</li>`;
    } else {
      if (inList) { html += "</ul>"; inList = false; }
      html += `<p>${formatInline(trimmed)}</p>`;
    }
  }
  if (inList) html += "</ul>";
  return html;
}

function formatInline(text) {
  return text
    .replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>")
    .replace(/`(.+?)`/g, "<code>$1</code>");
}

analyzeForm.addEventListener("submit", async (e) => {
  e.preventDefault();
  hideError();
  resultsSection.classList.add("hidden");

  const formData = new FormData();
  formData.append("input_type", activeType);

  if (activeType === "video") {
    if (!videoFile.files[0]) return showError("Please select a video file.");
    formData.append("file", videoFile.files[0]);
    formData.append("frame_count", frameCountInput.value);
  } else if (activeType === "youtube") {
    if (!youtubeUrl.value.trim()) return showError("Please enter a YouTube URL.");
    formData.append("youtube_url", youtubeUrl.value.trim());
    formData.append("frame_count", frameCountInput.value);
  } else if (activeType === "text") {
    if (!textContent.value.trim()) return showError("Please enter some text paragraphs.");
    formData.append("text_content", textContent.value);
  } else if (activeType === "document") {
    if (!docFile.files[0]) return showError("Please select a PDF, DOCX, TXT, or MD file.");
    formData.append("file", docFile.files[0]);
  } else if (activeType === "image") {
    if (!imageFile.files[0]) return showError("Please select an image file (JPG, PNG, WEBP, BMP, or GIF).");
    formData.append("file", imageFile.files[0]);
  }

  analyzeBtn.disabled = true;
  progressBox.classList.remove("hidden");
  updateProgress(5, "Submitting job...");

  try {
    const res = await fetch(`${API_BASE}/api/analyze`, {
      method: "POST",
      body: formData,
    });
    const data = await res.json();
    if (!res.ok) {
      throw new Error(data.detail || "Failed to start analysis.");
    }
    pollJob(data.job_id);
  } catch (err) {
    analyzeBtn.disabled = false;
    progressBox.classList.add("hidden");
    showError(err.message);
  }
});

function updateProgress(pct, stepText) {
  progressFill.style.width = `${pct}%`;
  progressPct.textContent = `${pct}%`;
  progressStep.textContent = stepText;
}

function pollJob(jobId) {
  if (pollTimer) clearInterval(pollTimer);
  pollTimer = setInterval(async () => {
    try {
      const res = await fetch(`${API_BASE}/api/status/${jobId}`);
      const job = await res.json();
      if (!res.ok) throw new Error(job.detail || "Status check failed.");

      updateProgress(job.progress || 0, job.step || "Processing...");

      if (job.status === "completed") {
        clearInterval(pollTimer);
        analyzeBtn.disabled = false;
        renderResult(job.result);
      } else if (job.status === "failed") {
        clearInterval(pollTimer);
        analyzeBtn.disabled = false;
        showError(job.error || "Processing failed.");
      }
    } catch (err) {
      clearInterval(pollTimer);
      analyzeBtn.disabled = false;
      showError(err.message);
    }
  }, 1000);
}

function renderResult(result) {
  currentMarkdown = result.summary_markdown || "";
  currentTitle = result.title || "summary";
  resultTitle.textContent = result.title || "Summary Report";

  const pills = [
    `<span class="badge">${escapeHtml(result.input_type.toUpperCase())}</span>`,
    `<span class="badge ok">${escapeHtml(result.provider || "AI")}</span>`,
  ];
  if (result.has_frames) {
    pills.push(`<span class="badge">${result.frame_count} Keyframes</span>`);
  } else if (result.meta && result.meta.dimensions) {
    pills.push(`<span class="badge">${escapeHtml(result.meta.dimensions)}</span>`);
    if (result.meta.format) {
      pills.push(`<span class="badge">${escapeHtml(result.meta.format)}</span>`);
    }
  } else if (result.meta && result.meta.word_count) {
    pills.push(`<span class="badge">${result.meta.word_count} Words</span>`);
    if (result.meta.pages) {
      pills.push(`<span class="badge">${result.meta.pages} Pages</span>`);
    }
  }
  metaPills.innerHTML = pills.join("");
  summaryContent.innerHTML = renderMarkdown(currentMarkdown);

  // Keyframes gallery ONLY for video / youtube, or single image preview for image mode
  if (result.has_frames && result.frames && result.frames.length > 0) {
    framesCard.classList.remove("hidden");
    framesTitle.textContent = "Extracted Keyframes";
    framesSubtitle.textContent = `${result.frames.length} representative frames extracted from the video (click any frame to enlarge)`;
    framesGrid.innerHTML = result.frames
      .map(
        (f) => `
        <div class="frame-item" data-src="${API_BASE}${f.url}" data-caption="Frame #${f.index} • ${f.timestamp_str}">
          <img src="${API_BASE}${f.url}" alt="Keyframe ${f.index}" loading="lazy" />
          <div class="frame-caption">
            <span>Frame #${f.index}</span>
            <span class="badge">${f.timestamp_str}</span>
          </div>
        </div>`
      )
      .join("");

    document.querySelectorAll(".frame-item").forEach((el) => {
      el.addEventListener("click", () => {
        lightboxImg.src = el.dataset.src;
        lightboxCaption.textContent = el.dataset.caption;
        lightbox.classList.remove("hidden");
      });
    });
  } else if (result.image_url) {
    framesCard.classList.remove("hidden");
    framesTitle.textContent = "Uploaded Image";
    framesSubtitle.textContent = "Click the image to enlarge";
    framesGrid.innerHTML = `
      <div class="frame-item" data-src="${API_BASE}${result.image_url}" data-caption="${escapeHtml(result.title || "Uploaded Image")}">
        <img src="${API_BASE}${result.image_url}" alt="${escapeHtml(result.title || "Uploaded Image")}" loading="lazy" />
        <div class="frame-caption">
          <span>${escapeHtml(result.title || "Image")}</span>
          <span class="badge">${escapeHtml((result.meta && result.meta.dimensions) || "Image")}</span>
        </div>
      </div>`;

    document.querySelectorAll(".frame-item").forEach((el) => {
      el.addEventListener("click", () => {
        lightboxImg.src = el.dataset.src;
        lightboxCaption.textContent = el.dataset.caption;
        lightbox.classList.remove("hidden");
      });
    });
  } else {
    framesCard.classList.add("hidden");
    framesGrid.innerHTML = "";
  }

  // Video extras (objects & transcript)
  const hasObjects = result.objects && result.objects.length > 0;
  const hasTranscript = Boolean(result.transcript && result.transcript.trim());
  if (hasObjects || hasTranscript) {
    videoExtrasCard.classList.remove("hidden");
    if (hasObjects) {
      objectsSection.classList.remove("hidden");
      objectsList.innerHTML = result.objects
        .map((o) => `<span class="badge">${escapeHtml(o.label)} (${o.count}x)</span>`)
        .join("");
    } else {
      objectsSection.classList.add("hidden");
    }

    if (hasTranscript) {
      transcriptSection.classList.remove("hidden");
      transcriptText.textContent = result.transcript;
    } else {
      transcriptSection.classList.add("hidden");
    }
  } else {
    videoExtrasCard.classList.add("hidden");
  }

  resultsSection.classList.remove("hidden");
}

document.getElementById("copyBtn").addEventListener("click", async () => {
  if (!currentMarkdown) return;
  await navigator.clipboard.writeText(currentMarkdown);
  const btn = document.getElementById("copyBtn");
  btn.textContent = "Copied!";
  setTimeout(() => (btn.textContent = "Copy Summary"), 1500);
});

document.getElementById("downloadBtn").addEventListener("click", () => {
  if (!currentMarkdown) return;
  const blob = new Blob([currentMarkdown], { type: "text/markdown" });
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = `${currentTitle.replace(/[^a-z0-9_-]/gi, "_").slice(0, 40)}_summary.md`;
  a.click();
});

lightboxClose.addEventListener("click", () => lightbox.classList.add("hidden"));
lightbox.addEventListener("click", (e) => {
  if (e.target === lightbox) lightbox.classList.add("hidden");
});
