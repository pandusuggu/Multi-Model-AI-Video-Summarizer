const API_BASE = window.location.protocol === "file:" ? "http://localhost:8000" : "";

let activeType = "video";
let currentMarkdown = "";
let currentTitle = "summary";
let pollTimer = null;
let activeCharts = [];
let mermaidInitialized = false;

const CHART_COLORS = [
  "rgba(99, 102, 241, 0.82)",
  "rgba(34, 211, 238, 0.82)",
  "rgba(52, 211, 153, 0.82)",
  "rgba(251, 191, 36, 0.82)",
  "rgba(244, 114, 182, 0.82)",
  "rgba(167, 139, 250, 0.82)",
];

const CHART_BORDERS = [
  "#6366f1",
  "#22d3ee",
  "#34d399",
  "#fbbf24",
  "#f472b6",
  "#a78bfa",
];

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

const audioFile = document.getElementById("audioFile");
const audioDropzone = document.getElementById("audioDropzone");
const audioFileLabel = document.getElementById("audioFileLabel");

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

const themeToggle = document.getElementById("themeToggle");
const themeIcon = document.getElementById("themeIcon");
const themeLabel = document.getElementById("themeLabel");

function getCurrentTheme() {
  return document.documentElement.getAttribute("data-theme") === "light" ? "light" : "dark";
}

function applyTheme(theme) {
  document.documentElement.setAttribute("data-theme", theme);
  localStorage.setItem("theme", theme);
  if (theme === "light") {
    themeIcon.textContent = "🌙";
    themeLabel.textContent = "Dark";
  } else {
    themeIcon.textContent = "☀️";
    themeLabel.textContent = "Light";
  }
  mermaidInitialized = false;
  if (currentMarkdown && !resultsSection.classList.contains("hidden")) {
    summaryContent.innerHTML = renderMarkdown(currentMarkdown);
    renderVisualizations(summaryContent);
  }
}

applyTheme(localStorage.getItem("theme") || "dark");
themeToggle.addEventListener("click", () => {
  applyTheme(getCurrentTheme() === "dark" ? "light" : "dark");
});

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
setupDropzone(audioDropzone, audioFile, audioFileLabel, "Drag & drop an audio file here, or click to browse");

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

// Lightweight Markdown -> HTML renderer (supports fenced code blocks for mermaid & chartjson)
function renderMarkdown(md) {
  const rawLines = (md || "").replace(/\r\n?/g, "\n").split("\n");
  let html = "";
  let inList = false;
  let inCode = false;
  let codeLang = "";
  let codeLines = [];

  for (const rawLine of rawLines) {
    const trimmed = rawLine.trim();

    if (trimmed.startsWith("```")) {
      if (!inCode) {
        if (inList) {
          html += "</ul>";
          inList = false;
        }
        inCode = true;
        codeLang = trimmed.slice(3).trim().toLowerCase().replace(/[^a-z0-9_-]/g, "");
        codeLines = [];
      } else {
        const cls = codeLang ? ` class="language-${codeLang}"` : "";
        html += `<pre><code${cls}>${escapeHtml(codeLines.join("\n"))}</code></pre>`;
        inCode = false;
        codeLang = "";
        codeLines = [];
      }
      continue;
    }

    if (inCode) {
      codeLines.push(rawLine);
      continue;
    }

    const escaped = escapeHtml(trimmed);
    if (!escaped) {
      if (inList) {
        html += "</ul>";
        inList = false;
      }
      continue;
    }
    if (escaped.startsWith("### ")) {
      if (inList) { html += "</ul>"; inList = false; }
      html += `<h3>${formatInline(escaped.slice(4))}</h3>`;
    } else if (escaped.startsWith("## ")) {
      if (inList) { html += "</ul>"; inList = false; }
      html += `<h2>${formatInline(escaped.slice(3))}</h2>`;
    } else if (escaped.startsWith("# ")) {
      if (inList) { html += "</ul>"; inList = false; }
      html += `<h2>${formatInline(escaped.slice(2))}</h2>`;
    } else if (escaped.startsWith("&gt; ")) {
      if (inList) { html += "</ul>"; inList = false; }
      html += `<blockquote>${formatInline(escaped.slice(5))}</blockquote>`;
    } else if (escaped.startsWith("- ") || escaped.startsWith("* ")) {
      if (!inList) {
        html += "<ul>";
        inList = true;
      }
      html += `<li>${formatInline(escaped.slice(2))}</li>`;
    } else {
      if (inList) { html += "</ul>"; inList = false; }
      html += `<p>${formatInline(escaped)}</p>`;
    }
  }
  if (inCode) {
    const cls = codeLang ? ` class="language-${codeLang}"` : "";
    html += `<pre><code${cls}>${escapeHtml(codeLines.join("\n"))}</code></pre>`;
  }
  if (inList) html += "</ul>";
  return html;
}

function formatInline(text) {
  return text
    .replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>")
    .replace(/`(.+?)`/g, "<code>$1</code>");
}

function initMermaidOnce() {
  if (mermaidInitialized || typeof mermaid === "undefined") return;
  const isLight = getCurrentTheme() === "light";
  mermaid.initialize({
    startOnLoad: false,
    theme: isLight ? "default" : "dark",
    securityLevel: "loose",
    suppressErrors: true,
    themeVariables: isLight
      ? {
          darkMode: false,
          background: "#f8fafc",
          mainBkg: "#e0e7ff",
          nodeBkg: "#e0e7ff",
          primaryColor: "#e0e7ff",
          primaryTextColor: "#0f172a",
          primaryBorderColor: "#4f46e5",
          lineColor: "#0891b2",
          secondaryColor: "#cffafe",
          secondaryTextColor: "#0f172a",
          tertiaryColor: "#f1f5f9",
          tertiaryTextColor: "#0f172a",
          textColor: "#0f172a",
          nodeTextColor: "#0f172a",
          edgeLabelBackground: "#f8fafc",
          fontFamily: "Inter, Segoe UI, system-ui, sans-serif",
        }
      : {
          darkMode: true,
          background: "#0f172a",
          mainBkg: "#1e293b",
          nodeBkg: "#1e293b",
          primaryColor: "#312e81",
          primaryTextColor: "#f8fafc",
          primaryBorderColor: "#818cf8",
          lineColor: "#38bdf8",
          secondaryColor: "#0f766e",
          secondaryTextColor: "#f8fafc",
          tertiaryColor: "#1e293b",
          tertiaryTextColor: "#f8fafc",
          textColor: "#f8fafc",
          nodeTextColor: "#f8fafc",
          edgeLabelBackground: "#0f172a",
          cScale0: "#3730a3",
          cScale1: "#0e7490",
          cScale2: "#047857",
          cScale3: "#b45309",
          cScale4: "#7e22ce",
          cScale5: "#be123c",
          cScale6: "#1d4ed8",
          cScale7: "#0f766e",
          cScaleLabel0: "#f8fafc",
          cScaleLabel1: "#f8fafc",
          cScaleLabel2: "#f8fafc",
          cScaleLabel3: "#f8fafc",
          cScaleLabel4: "#f8fafc",
          cScaleLabel5: "#f8fafc",
          cScaleLabel6: "#f8fafc",
          cScaleLabel7: "#f8fafc",
          fontFamily: "Inter, Segoe UI, system-ui, sans-serif",
        },
  });
  mermaidInitialized = true;
}

function createVizCard(titleText, downloadLabel, onDownload) {
  const card = document.createElement("div");
  card.className = "viz-card";

  const header = document.createElement("div");
  header.className = "viz-header";

  const titleEl = document.createElement("span");
  titleEl.className = "viz-title";
  titleEl.textContent = titleText;

  const btn = document.createElement("button");
  btn.type = "button";
  btn.className = "secondary-btn viz-download-btn";
  btn.textContent = downloadLabel;
  btn.addEventListener("click", onDownload);

  header.appendChild(titleEl);
  header.appendChild(btn);
  card.appendChild(header);
  return card;
}

function triggerDownload(url, filename) {
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  a.click();
}

async function renderVisualizations(container) {
  activeCharts.forEach((ch) => {
    try { ch.destroy(); } catch { /* ignore */ }
  });
  activeCharts = [];

  // 1. Render Mermaid diagrams
  const mermaidBlocks = container.querySelectorAll("pre > code.language-mermaid");
  if (mermaidBlocks.length > 0 && typeof mermaid !== "undefined") {
    initMermaidOnce();
    let idx = 0;
    for (const codeEl of mermaidBlocks) {
      idx += 1;
      const preEl = codeEl.parentElement;
      const rawCode = (codeEl.textContent || "").trim();
      if (!rawCode) continue;

      const renderId = `mermaid-svg-${Date.now()}-${idx}`;
      try {
        if (typeof mermaid.parse === "function") {
          await mermaid.parse(rawCode);
        }
        const { svg } = await mermaid.render(renderId, rawCode);
        const body = document.createElement("div");
        body.className = "mermaid-container";
        body.innerHTML = svg;

        const card = createVizCard("Diagram", "Download SVG", () => {
          const blob = new Blob([svg], { type: "image/svg+xml;charset=utf-8" });
          const blobUrl = URL.createObjectURL(blob);
          triggerDownload(blobUrl, `diagram_${idx}.svg`);
          setTimeout(() => URL.revokeObjectURL(blobUrl), 1000);
        });
        card.appendChild(body);
        preEl.replaceWith(card);
      } catch (err) {
        const stray = document.getElementById(`d${renderId}`) || document.getElementById(renderId);
        if (stray) stray.remove();
        console.warn("Mermaid render failed; keeping raw code fallback:", err);
        preEl.classList.add("viz-fallback-code");
      }
    }
  }

  // 2. Render Chart.js charts
  const chartBlocks = container.querySelectorAll("pre > code.language-chartjson");
  if (chartBlocks.length > 0 && typeof Chart !== "undefined") {
    let idx = 0;
    for (const codeEl of chartBlocks) {
      idx += 1;
      const preEl = codeEl.parentElement;
      const rawJson = (codeEl.textContent || "").trim();
      if (!rawJson) continue;

      try {
        const spec = JSON.parse(rawJson);
        const allowedTypes = new Set(["bar", "line", "pie", "doughnut"]);
        if (
          !spec ||
          !allowedTypes.has(spec.type) ||
          !Array.isArray(spec.labels) ||
          !Array.isArray(spec.datasets) ||
          spec.datasets.length === 0
        ) {
          throw new Error("Invalid chartjson schema");
        }

        const isCircular = spec.type === "pie" || spec.type === "doughnut";
        const datasets = spec.datasets.map((ds, dsIdx) => {
          const color = CHART_COLORS[dsIdx % CHART_COLORS.length];
          const border = CHART_BORDERS[dsIdx % CHART_BORDERS.length];
          return {
            label: ds.label || `Series ${dsIdx + 1}`,
            data: Array.isArray(ds.data) ? ds.data : [],
            backgroundColor: isCircular
              ? spec.labels.map((_, i) => CHART_COLORS[i % CHART_COLORS.length])
              : color,
            borderColor: isCircular
              ? spec.labels.map((_, i) => CHART_BORDERS[i % CHART_BORDERS.length])
              : border,
            borderWidth: 2,
            borderRadius: spec.type === "bar" ? 6 : 0,
            tension: spec.type === "line" ? 0.3 : 0,
          };
        });

        const wrapper = document.createElement("div");
        wrapper.className = "chart-wrapper";
        const canvas = document.createElement("canvas");
        wrapper.appendChild(canvas);

        const chartTitle = spec.title || "Data Chart";
        const card = createVizCard(chartTitle, "Download PNG", () => {
          const pngUrl = canvas.toDataURL("image/png");
          const safeName = chartTitle.replace(/[^a-z0-9_-]/gi, "_").slice(0, 40) || `chart_${idx}`;
          triggerDownload(pngUrl, `${safeName}.png`);
        });
        card.appendChild(wrapper);
        preEl.replaceWith(card);

        const isLight = getCurrentTheme() === "light";
        const legendColor = isLight ? "#0f172a" : "#e2e8f0";
        const tickColor = isLight ? "#475569" : "#cbd5e1";
        const gridColor = isLight ? "rgba(15, 23, 42, 0.08)" : "rgba(255, 255, 255, 0.08)";

        const chartInstance = new Chart(canvas.getContext("2d"), {
          type: spec.type,
          data: { labels: spec.labels, datasets },
          options: {
            responsive: true,
            maintainAspectRatio: false,
            plugins: {
              legend: {
                labels: { color: legendColor, font: { size: 12 } },
              },
            },
            scales: isCircular
              ? {}
              : {
                  x: {
                    ticks: { color: tickColor },
                    grid: { color: gridColor },
                  },
                  y: {
                    ticks: { color: tickColor },
                    grid: { color: gridColor },
                  },
                },
          },
        });
        activeCharts.push(chartInstance);
      } catch (err) {
        console.warn("Chart.js parse/render failed; keeping raw code fallback:", err);
        preEl.classList.add("viz-fallback-code");
      }
    }
  }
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
  } else if (activeType === "audio") {
    if (!audioFile.files[0]) return showError("Please select an audio file (MP3, WAV, M4A, OGG, FLAC, AAC, or WMA).");
    formData.append("file", audioFile.files[0]);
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
  renderVisualizations(summaryContent);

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

// Cursor-following glow for all buttons (works on static & dynamic buttons)
const GLOW_BTN_SELECTOR = ".tab, .primary-btn, .secondary-btn, .theme-toggle";
document.addEventListener("pointermove", (e) => {
  const btn = e.target.closest(GLOW_BTN_SELECTOR);
  if (!btn) return;
  const rect = btn.getBoundingClientRect();
  btn.style.setProperty("--mx", `${e.clientX - rect.left}px`);
  btn.style.setProperty("--my", `${e.clientY - rect.top}px`);
});
