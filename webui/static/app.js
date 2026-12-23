let profilesData = {};
let selectedFiles = [];
let pollTimer = null;

const $ = (id) => document.getElementById(id);

function countScenes(text) {
  return text.split(/\n\s*\n/).map(s => s.trim()).filter(Boolean).length;
}

function updateSceneCount() {
  const n = countScenes($("script").value);
  const imgs = selectedFiles.length;
  let msg = `${n} scene(s) detected, ${imgs} image(s) selected`;
  if (n > 0 && imgs > 0 && n !== imgs) {
    msg += ` -- MISMATCH: need exactly ${n} images`;
  }
  $("sceneCount").textContent = msg;
}

async function loadProfiles() {
  const res = await fetch("/api/profiles");
  profilesData = await res.json();
  const sel = $("profile");
  sel.innerHTML = "";
  for (const name of Object.keys(profilesData)) {
    const opt = document.createElement("option");
    opt.value = name;
    opt.textContent = name;
    sel.appendChild(opt);
  }
  applyProfileDefaults();
}

async function loadVoices() {
  const res = await fetch("/api/voices");
  const data = await res.json();
  const sel = $("voice");
  sel.innerHTML = "";
  for (const v of data.voices) {
    const opt = document.createElement("option");
    opt.value = v;
    opt.textContent = v;
    sel.appendChild(opt);
  }
}

function captionsKey(profile) {
  return `captions_pref_${profile}`;
}

function loadCaptionsPref() {
  const stored = localStorage.getItem(captionsKey($("profile").value));
  $("captions").checked = stored === null ? true : stored === "true";
}

function saveCaptionsPref() {
  localStorage.setItem(captionsKey($("profile").value), $("captions").checked);
}

function applyProfileDefaults() {
  const profile = $("profile").value;
  const lang = $("lang").value;
  const info = profilesData[profile];
  if (!info) return;
  $("voice").value = info.voice[lang];
  $("speed").value = info.speed[lang];
  $("speedVal").textContent = info.speed[lang];
  loadCaptionsPref();
}

function renderThumbs() {
  const wrap = $("thumbs");
  wrap.innerHTML = "";
  selectedFiles.forEach((file, i) => {
    const div = document.createElement("div");
    div.className = "thumb";
    div.draggable = true;
    div.dataset.index = i;

    const img = document.createElement("img");
    img.src = URL.createObjectURL(file);
    div.appendChild(img);

    const idx = document.createElement("div");
    idx.className = "idx";
    idx.textContent = i + 1;
    div.appendChild(idx);

    div.addEventListener("dragstart", (e) => {
      div.classList.add("dragging");
      e.dataTransfer.setData("text/plain", i);
    });
    div.addEventListener("dragend", () => div.classList.remove("dragging"));
    div.addEventListener("dragover", (e) => e.preventDefault());
    div.addEventListener("drop", (e) => {
      e.preventDefault();
      const from = parseInt(e.dataTransfer.getData("text/plain"), 10);
      const to = parseInt(div.dataset.index, 10);
      const [moved] = selectedFiles.splice(from, 1);
      selectedFiles.splice(to, 0, moved);
      renderThumbs();
      updateSceneCount();
    });

    wrap.appendChild(div);
  });
}

async function loadRecent() {
  const res = await fetch("/api/recent");
  const data = await res.json();
  const list = $("recentList");
  list.innerHTML = "";
  if (!data.recent.length) {
    const li = document.createElement("li");
    li.textContent = "No renders yet.";
    list.appendChild(li);
    return;
  }
  for (const item of data.recent) {
    const li = document.createElement("li");
    li.textContent = item.job;
    li.addEventListener("click", () => showResult(item.video_url));
    list.appendChild(li);
  }
}

function renderWarnings(warnings) {
  const box = $("warningsBox");
  if (!warnings.length) {
    box.classList.add("hidden");
    box.innerHTML = "";
    return;
  }
  box.classList.remove("hidden");
  box.innerHTML = warnings.map(w => `<div>${w}</div>`).join("");
}

function showResult(videoUrl) {
  $("resultBox").classList.remove("hidden");
  $("resultVideo").src = videoUrl;
  $("downloadLink").href = videoUrl;
}

function setProgress(percent, label) {
  $("progressWrap").classList.remove("hidden");
  $("progressFill").style.width = percent + "%";
  $("progressLabel").textContent = label;
}

function showError(msg) {
  $("errorBox").textContent = msg;
  $("errorBox").classList.remove("hidden");
}

function clearError() {
  $("errorBox").classList.add("hidden");
  $("errorBox").textContent = "";
}

async function pollJob(jobId) {
  const res = await fetch(`/api/jobs/${jobId}`);
  const job = await res.json();

  if (job.error) {
    clearInterval(pollTimer);
    $("renderBtn").disabled = false;
    showError(job.detail || job.error);
    $("progressWrap").classList.add("hidden");
    return;
  }

  setProgress(job.percent || 0, `${job.stage || "working"}: ${job.detail || ""}`);
  renderWarnings(job.warnings || []);

  if (job.status === "done") {
    clearInterval(pollTimer);
    $("renderBtn").disabled = false;
    showResult(job.video_url);
    loadRecent();
  }
}

async function startRender() {
  clearError();
  const scriptText = $("script").value.trim();
  if (!scriptText) {
    showError("Script is empty.");
    return;
  }
  if (selectedFiles.length === 0) {
    showError("No images selected.");
    return;
  }
  const n = countScenes(scriptText);
  if (n !== selectedFiles.length) {
    showError(`${n} scenes but only ${selectedFiles.length} images.`);
    return;
  }

  const form = new FormData();
  form.append("script", scriptText);
  form.append("profile", $("profile").value);
  form.append("format", $("format").value);
  form.append("lang", $("lang").value);
  form.append("voice", $("voice").value);
  form.append("speed", $("speed").value);
  form.append("hook", $("hook").value);
  form.append("captions", $("captions").checked);
  form.append("auto_animation", $("autoAnimation").checked);
  form.append("pace", $("pace").value);
  for (const file of selectedFiles) {
    form.append("images", file);
  }

  $("renderBtn").disabled = true;
  $("resultBox").classList.add("hidden");
  renderWarnings([]);
  setProgress(0, "Uploading...");

  try {
    const res = await fetch("/api/render", { method: "POST", body: form });
    if (!res.ok) {
      const data = await res.json().catch(() => ({}));
      throw new Error(data.error || `Request failed (${res.status})`);
    }
    const data = await res.json();
    pollTimer = setInterval(() => pollJob(data.job_id), 1000);
  } catch (e) {
    $("renderBtn").disabled = false;
    $("progressWrap").classList.add("hidden");
    showError(e.message);
  }
}

$("imagesInput").addEventListener("change", (e) => {
  selectedFiles = Array.from(e.target.files);
  renderThumbs();
  updateSceneCount();
});

$("script").addEventListener("input", updateSceneCount);
$("profile").addEventListener("change", applyProfileDefaults);
$("lang").addEventListener("change", applyProfileDefaults);
$("speed").addEventListener("input", () => $("speedVal").textContent = $("speed").value);
$("captions").addEventListener("change", saveCaptionsPref);
$("renderBtn").addEventListener("click", startRender);
$("previewVoiceBtn").addEventListener("click", () => {
  const audio = $("previewAudio");
  audio.src = `/api/voice_sample/${$("voice").value}`;
  audio.play();
});

loadProfiles();
loadVoices();
loadRecent();
