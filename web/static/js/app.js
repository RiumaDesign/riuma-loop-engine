// State management
let currentVideoPath = null;
let currentCandidate = null;
let previewData = null;

// DOM Elements
const dropzone = document.getElementById('dropzone');
const fileInput = document.getElementById('fileInput');
const dropzoneText = document.getElementById('dropzoneText');
const videoPlayer = document.getElementById('videoPlayer');
const videoPlaceholder = document.getElementById('videoPlaceholder');
const abSwitcher = document.getElementById('abSwitcher');
const btnModeSeamless = document.getElementById('btnModeSeamless');
const btnModeRaw = document.getElementById('btnModeRaw');

const btnAnalyze = document.getElementById('btnAnalyze');
const btnPreview = document.getElementById('btnPreview');
const btnRender = document.getElementById('btnRender');

const progressCard = document.getElementById('progressCard');
const progressMsg = document.getElementById('progressMsg');
const progressPct = document.getElementById('progressPct');
const progressBar = document.getElementById('progressBar');

const crossfadeSlider = document.getElementById('crossfadeSlider');
const crossfadeVal = document.getElementById('crossfadeVal');
const targetDuration = document.getElementById('targetDuration');
const customDuration = document.getElementById('customDuration');

// Initialization
document.addEventListener('DOMContentLoaded', () => {
  fetchHardwareInfo();
  setupEventListeners();
});

function fetchHardwareInfo() {
  fetch('/api/hardware')
    .then(r => r.json())
    .then(data => {
      const hwText = document.getElementById('hwText');
      if (data.has_hw) {
        hwText.innerText = `${data.type} Acceleration Active`;
      } else {
        hwText.innerText = `CPU Mode (${data.type})`;
      }
    })
    .catch(() => {
      document.getElementById('hwText').innerText = "System Ready";
    });
}

function setupEventListeners() {
  // Dropzone
  dropzone.addEventListener('click', () => fileInput.click());
  dropzone.addEventListener('dragover', (e) => {
    e.preventDefault();
    dropzone.classList.add('dragover');
  });
  dropzone.addEventListener('dragleave', () => dropzone.classList.remove('dragover'));
  dropzone.addEventListener('drop', (e) => {
    e.preventDefault();
    dropzone.classList.remove('dragover');
    if (e.dataTransfer.files.length > 0) {
      uploadFile(e.dataTransfer.files[0]);
    }
  });
  fileInput.addEventListener('change', (e) => {
    if (e.target.files.length > 0) {
      uploadFile(e.target.files[0]);
    }
  });

  // Slider
  crossfadeSlider.addEventListener('input', (e) => {
    const v = parseFloat(e.target.value);
    crossfadeVal.innerText = v === 0 ? "Auto Adaptif" : `${v.toFixed(1)} s`;
  });

  const audioCrossfadeSlider = document.getElementById('audioCrossfadeSlider');
  const audioCrossfadeVal = document.getElementById('audioCrossfadeVal');
  if (audioCrossfadeSlider) {
    audioCrossfadeSlider.addEventListener('input', (e) => {
      const v = parseFloat(e.target.value);
      audioCrossfadeVal.innerText = `${v.toFixed(1)} s`;
    });
  }

  // Target Duration custom toggle
  targetDuration.addEventListener('change', (e) => {
    customDuration.style.display = e.target.value === 'custom' ? 'block' : 'none';
  });
}

function setActionButtonsEnabled(enabled) {
  btnAnalyze.disabled = !enabled;
  btnPreview.disabled = !enabled;
  btnRender.disabled = !enabled;
}

function showProgress(show, msg = "", pct = 0) {
  progressCard.style.display = show ? 'block' : 'none';
  if (show) {
    progressMsg.innerText = msg;
    progressPct.innerText = `${Math.round(pct)}%`;
    progressBar.style.width = `${pct}%`;
  }
}

function uploadFile(file) {
  const formData = new FormData();
  formData.append('file', file);

  dropzoneText.innerText = `Mengupload ${file.name}...`;
  showProgress(true, "Mengupload video...", 30);

  fetch('/api/upload', {
    method: 'POST',
    body: formData
  })
    .then(r => r.json())
    .then(data => {
      showProgress(false);
      handleVideoLoaded(data.path, data.filename, `/api/stream?path=${encodeURIComponent(data.path)}`);
    })
    .catch(err => {
      showProgress(false);
      alert("Gagal mengupload video: " + err);
    });
}

function loadSample(sampleName) {
  showProgress(true, `Menghasilkan sampel sintetis: ${sampleName}...`, 40);
  fetch('/api/sample', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ name: sampleName })
  })
    .then(r => r.json())
    .then(data => {
      showProgress(false);
      handleVideoLoaded(data.path, `${sampleName}_ambience.mp4`, `/api/stream?path=${encodeURIComponent(data.path)}`);
    })
    .catch(err => {
      showProgress(false);
      alert("Gagal menghasilkan sampel: " + err);
    });
}

function handleVideoLoaded(path, name, streamUrl) {
  currentVideoPath = path;
  dropzoneText.innerText = `Video Aktif: ${name}`;
  videoPlaceholder.style.display = 'none';
  videoPlayer.src = streamUrl;
  videoPlayer.play().catch(() => {});
  abSwitcher.style.display = 'none';

  setActionButtonsEnabled(true);
  // Trigger auto-analysis
  analyzeVideo();
}

function analyzeVideo() {
  if (!currentVideoPath) return;

  showProgress(true, "Menganalisis karakteristik video & audio...", 20);
  setActionButtonsEnabled(false);

  fetch('/api/analyze', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ path: currentVideoPath })
  })
    .then(r => r.json())
    .then(data => {
      showProgress(false);
      setActionButtonsEnabled(true);
      displayAnalysisResults(data);
    })
    .catch(err => {
      showProgress(false);
      setActionButtonsEnabled(true);
      alert("Gagal menganalisis video: " + err);
    });
}

function displayAnalysisResults(data) {
  const card = document.getElementById('analysisCard');
  card.style.display = 'block';

  // Metrics grid
  const grid = document.getElementById('metricsGrid');
  grid.innerHTML = `
    <div class="metric-box">
      <div class="metric-label">Durasi</div>
      <div class="metric-value">${data.video.duration}s</div>
    </div>
    <div class="metric-box">
      <div class="metric-label">Resolusi & FPS</div>
      <div class="metric-value">${data.video.width}x${data.video.height} @ ${data.video.fps}</div>
    </div>
    <div class="metric-box">
      <div class="metric-label">Motion Intensity</div>
      <div class="metric-value">${(data.video.motion_intensity * 100).toFixed(0)}%</div>
    </div>
    <div class="metric-box">
      <div class="metric-label">Brightness Stb.</div>
      <div class="metric-value">${(data.video.brightness_stability * 100).toFixed(0)}%</div>
    </div>
    <div class="metric-box">
      <div class="metric-label">Mode Disarankan</div>
      <div class="metric-value" style="color: var(--accent-cyan);">${data.video.recommended_mode.toUpperCase()}</div>
    </div>
    <div class="metric-box">
      <div class="metric-label">Audio Loudness</div>
      <div class="metric-value">${data.audio.has_audio ? data.audio.lufs_loudness + ' LUFS' : 'No Audio'}</div>
    </div>
  `;

  // Candidates table
  const tbody = document.getElementById('candidateTbody');
  tbody.innerHTML = '';
  data.candidates.forEach((c, idx) => {
    const tr = document.createElement('tr');
    if (idx === 0) {
      tr.classList.add('selected');
      currentCandidate = c;
    }
    tr.innerHTML = `
      <td>#${c.candidate_id}</td>
      <td><strong>${c.start_time.toFixed(2)}s ➔ ${c.end_time.toFixed(2)}s</strong></td>
      <td>${c.visual_similarity.toFixed(1)}%</td>
      <td>${c.motion_continuity.toFixed(1)}%</td>
      <td>${c.brightness_continuity.toFixed(1)}%</td>
      <td>${c.recommended_transition_sec.toFixed(2)}s</td>
      <td><strong style="color: var(--accent-green);">${c.overall_score.toFixed(1)}%</strong></td>
    `;
    tr.onclick = () => {
      document.querySelectorAll('#candidateTbody tr').forEach(r => r.classList.remove('selected'));
      tr.classList.add('selected');
      currentCandidate = c;
      updateScorecard(c, data.quality_report);
    };
    tbody.appendChild(tr);
  });

  updateScorecard(data.candidates[0], data.quality_report);
}

function updateScorecard(cand, report) {
  document.getElementById('scoreStars').innerText = report.rating;
  document.getElementById('scoreVal').innerText = `${cand.overall_score.toFixed(1)}%`;
  
  const details = document.getElementById('scoreDetails');
  details.innerHTML = report.details.map(d => `<div>• ${d}</div>`).join('');

  const warnings = document.getElementById('scoreWarnings');
  if (report.warnings && report.warnings.length > 0) {
    warnings.innerHTML = report.warnings.map(w => `<div style="color: var(--accent-amber); font-size: 0.8rem;">⚠️ ${w}</div>`).join('');
  } else {
    warnings.innerHTML = `<div style="color: var(--accent-green); font-size: 0.8rem;">✓ Karakteristik video sangat cocok untuk seamless continuous loop.</div>`;
  }
}

function getSettingsPayload() {
  let dur = parseFloat(targetDuration.value);
  if (targetDuration.value === 'custom') {
    dur = parseFloat(customDuration.value) || 60.0;
  }

  const xf = parseFloat(crossfadeSlider.value);

  return {
    path: currentVideoPath,
    candidate: currentCandidate,
    duration: dur,
    mode: document.getElementById('loopMode').value,
    crossfade: xf > 0 ? xf : null,
    audio_crossfade: parseFloat(document.getElementById('audioCrossfadeSlider')?.value) || 2.0,
    smart_loop: document.getElementById('toggleSmartLoop').checked,
    motion_comp: document.getElementById('toggleMotion').checked,
    color_match: document.getElementById('toggleColorMatch').checked,
    audio_loop: document.getElementById('toggleAudioLoop').checked,
    zero_crossing: document.getElementById('toggleZeroCrossing').checked,
    loudnorm: document.getElementById('toggleLoudnorm').checked,
    randomize: document.getElementById('toggleRandomize').checked,
    hardware_accel: document.getElementById('toggleHW').checked
  };
}

function generatePreview() {
  if (!currentVideoPath) return;

  const payload = getSettingsPayload();
  showProgress(true, "Menghasilkan Fast Preview (A/B Comparison)...", 10);
  setActionButtonsEnabled(false);

  fetch('/api/preview', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload)
  })
    .then(async (r) => {
      const text = await r.text();
      let data;
      try { data = JSON.parse(text); } catch (e) { throw new Error(text || "Server error"); }
      if (!r.ok) throw new Error(data.detail || text);
      return data;
    })
    .then(data => {
      showProgress(false);
      setActionButtonsEnabled(true);
      previewData = data;
      abSwitcher.style.display = 'flex';
      switchPreview('seamless');
    })
    .catch(err => {
      showProgress(false);
      setActionButtonsEnabled(true);
      alert("Gagal menghasilkan preview: " + err.message);
    });
}

function switchPreview(mode) {
  if (!previewData) return;
  const currentTime = videoPlayer.currentTime;
  if (mode === 'seamless') {
    btnModeSeamless.classList.add('active');
    btnModeRaw.classList.remove('active');
    videoPlayer.src = `/api/stream?path=${encodeURIComponent(previewData.seamless_preview)}`;
  } else {
    btnModeSeamless.classList.remove('active');
    btnModeRaw.classList.add('active');
    videoPlayer.src = `/api/stream?path=${encodeURIComponent(previewData.raw_preview)}`;
  }
  videoPlayer.currentTime = currentTime;
  videoPlayer.play().catch(() => {});
}

function renderFinalVideo() {
  if (!currentVideoPath) return;

  const payload = getSettingsPayload();
  showProgress(true, "Mempersiapkan render video final...", 5);
  setActionButtonsEnabled(false);
  document.getElementById('downloadContainer').style.display = 'none';

  // Use EventSource for live SSE progress
  const eventSource = new EventSource('/api/render/progress');
  eventSource.onmessage = (event) => {
    try {
      const data = JSON.parse(event.data);
      showProgress(true, data.message, data.percent);
    } catch (e) {}
  };

  fetch('/api/render', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload)
  })
    .then(async (r) => {
      const text = await r.text();
      let data;
      try { data = JSON.parse(text); } catch (e) { throw new Error(text || "Server error"); }
      if (!r.ok) throw new Error(data.detail || text);
      return data;
    })
    .then(data => {
      eventSource.close();
      showProgress(true, "Render selesai!", 100);
      setTimeout(() => showProgress(false), 2000);
      setActionButtonsEnabled(true);

      // Setup download button
      const dlLink = document.getElementById('downloadLink');
      dlLink.href = `/api/stream?path=${encodeURIComponent(data.output_path)}`;
      document.getElementById('downloadContainer').style.display = 'block';

      // Load into player
      videoPlayer.src = dlLink.href;
      videoPlayer.play().catch(() => {});
      abSwitcher.style.display = 'none';

      alert(`🎉 Render Berhasil!\nTotal Loop: ${data.loop_count} kali\nDurasi: ${data.target_duration_sec}s\nAkselerasi: ${data.encoder_used}`);
    })
    .catch(err => {
      eventSource.close();
      showProgress(false);
      setActionButtonsEnabled(true);
      alert("Render gagal: " + err.message);
    });
}
