// spinup UI: no framework, no build step.
"use strict";

const $ = (sel, root = document) => root.querySelector(sel);
const $$ = (sel, root = document) => [...root.querySelectorAll(sel)];
const esc = (s) => String(s).replace(/[&<>"']/g, (c) =>
  ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

async function api(method, path, body) {
  const opts = { method, headers: {} };
  if (method !== "GET") {
    opts.headers["Content-Type"] = "application/json";
    opts.body = JSON.stringify(body || {});
  }
  const res = await fetch(path, opts);
  let data = null;
  try { data = await res.json(); } catch (_) { /* not JSON */ }
  if (!res.ok && res.status !== 422) {
    throw new Error((data && data.detail) || `${res.status} ${res.statusText}`);
  }
  return { status: res.status, data };
}

function toast(msg, type = "info") {
  const el = document.createElement("div");
  el.className = `toast ${type}`;
  el.textContent = msg;
  $("#toasts").appendChild(el);
  setTimeout(() => el.remove(), 4500);
}

async function startDocker(btn) {
  btn.disabled = true;
  try {
    const { data } = await api("POST", "/api/docker/start");
    toast(data.message);
    for (let i = 0; i < 60; i++) {
      await new Promise((r) => setTimeout(r, 2000));
      const s = await api("GET", "/api/status");
      if (s.data.docker.running) { location.reload(); return; }
    }
    toast("Docker is still not reachable. Check Docker Desktop.", "error");
  } catch (e) { toast(e.message, "error"); }
  btn.disabled = false;
}

// ---- YAML-ish highlighting ----------------------------------------------------------------
function highlight(el) {
  el.innerHTML = el.textContent.split("\n").map((line) => {
    if (/^\s*#/.test(line)) return `<span class="c">${esc(line)}</span>`;
    const m = line.match(/^(\s*-?\s*)([\w.\-/]+)(:)(.*)$/);
    if (m && !/^\s*-?\s*https?$/.test(m[1] + m[2])) {
      return `${esc(m[1])}<span class="k">${esc(m[2])}</span>${m[3]}${strings(m[4])}`;
    }
    return strings(line);
  }).join("\n");
}
function strings(s) {
  return esc(s).replace(/(&#39;.*?&#39;|&quot;.*?&quot;)/g, '<span class="s">$1</span>');
}

// ---- catalog --------------------------------------------------------------------------------
function initCatalog() {
  let cat = "";
  const apply = () => {
    const q = $("#q").value.trim().toLowerCase();
    let shown = 0;
    $$("#grid .card").forEach((c) => {
      const ok = (!cat || c.dataset.cat === cat) && (!q || c.dataset.text.includes(q));
      c.hidden = !ok;
      if (ok) shown++;
    });
    $("#no-results").hidden = shown > 0;
  };
  $("#q").addEventListener("input", apply);
  $$(".chip").forEach((chip) => chip.addEventListener("click", () => {
    $$(".chip").forEach((c) => c.classList.remove("active"));
    chip.classList.add("active");
    cat = chip.dataset.cat;
    apply();
  }));
}

// ---- configure ------------------------------------------------------------------------------
function togglePw(btn) {
  const input = btn.parentElement.querySelector("input");
  input.type = input.type === "password" ? "text" : "password";
}

function formRequest(form) {
  const req = { template: form.dataset.template, project: "", version: "", expose: false,
                ports: {}, fields: {} };
  $$("input, select", form).forEach((el) => {
    if (!el.name) return;
    if (el.name === "project") req.project = el.value.trim();
    else if (el.name === "version") req.version = el.value.trim();
    else if (el.name === "expose") req.expose = el.checked;
    else if (el.name === "accept_permissions") req.accept_permissions = el.checked;
    else if (el.name.startsWith("port:")) req.ports[el.name.slice(5)] = parseInt(el.value, 10) || 0;
    else if (el.name.startsWith("field:")) req.fields[el.name.slice(6)] = el.value;
  });
  return req;
}

function showErrors(form, errors) {
  $$("[data-err]", form).forEach((el) => {
    const msg = errors[el.dataset.err] || "";
    el.textContent = msg;
    const input = el.parentElement.querySelector("input:not([type=checkbox]), select");
    if (input) input.classList.toggle("invalid", !!msg);
  });
}

function initConfigure() {
  const form = $("#cfg");
  const pre = $("#preview");
  let tab = "compose", last = null, timer = null, seq = 0;

  const render = () => {
    if (!last) return;
    let text;
    if (tab === "compose") text = last.compose;
    else if (tab === "env") text = `# ${last.folder}/.env  (secrets masked in preview)\n` + last.env;
    else if (tab === "commands") {
      text = `# spinup runs these in ${last.folder}\n` + last.commands.join("\n");
    } else text = last.files[tab.slice(5)] || "";
    pre.textContent = text;
    highlight(pre);
  };

  const refresh = async () => {
    const mine = ++seq;
    try {
      const { data } = await api("POST", "/api/preview", formRequest(form));
      if (mine !== seq) return;
      last = data;
      showErrors(form, data.errors);
      const n = Object.keys(data.errors).length;
      $("#note").textContent = n ? `${n} field(s) need attention.`
        : (formRequest(form).expose ? "⚠ Ports will be reachable from your network."
          : "Ports bind to 127.0.0.1. Passwords left empty are generated.");
      render();
    } catch (e) { pre.textContent = "Preview failed: " + e.message; }
  };

  form.addEventListener("input", () => { clearTimeout(timer); timer = setTimeout(refresh, 250); });
  $$("#ptabs .tab").forEach((t) => t.addEventListener("click", () => {
    $$("#ptabs .tab").forEach((x) => x.classList.remove("active"));
    t.classList.add("active");
    tab = t.dataset.tab;
    render();
  }));

  $("#install").addEventListener("click", async (ev) => {
    const btn = ev.currentTarget;
    btn.disabled = true;
    try {
      const { status, data } = await api("POST", "/api/install", formRequest(form));
      if (status === 422) {
        showErrors(form, data.errors);
        toast("Please fix the highlighted fields.", "error");
        btn.disabled = false;
        return;
      }
      location.href = data.url;
    } catch (e) { toast(e.message, "error"); btn.disabled = false; }
  });
  refresh();
}

// ---- job ------------------------------------------------------------------------------------
function initJob(jobId, project, kind) {
  const term = $("#term");
  const order = ["validate", "pull", "start", "ready"];
  let current = "";

  const setStep = (step, failed = false) => {
    current = step || current;
    const idx = order.indexOf(current);
    $$("#steps .s").forEach((el, i) => {
      el.classList.toggle("done", i < idx || (current === "ready" && i === idx));
      el.classList.toggle("active", i === idx && current !== "ready" && !failed);
      el.classList.toggle("failed", failed && i === idx);
    });
  };

  const append = (text) => {
    const span = document.createElement("div");
    if (text.startsWith("▸")) span.className = "step";
    else if (text.startsWith("✖")) span.className = "fail";
    else if (text.includes("⚠")) span.className = "warn";
    span.textContent = text;
    term.appendChild(span);
    if ($("#follow").checked) term.scrollTop = term.scrollHeight;
  };

  const es = new EventSource(`/api/jobs/${jobId}/events`);
  es.onopen = () => { term.textContent = ""; };
  es.onmessage = async (ev) => {
    const msg = JSON.parse(ev.data);
    if (msg.type === "line") append(msg.text);
    else if (msg.type === "step") setStep(msg.step);
    else if (msg.type === "done") {
      es.close();
      const pill = $("#job-status");
      pill.textContent = msg.status;
      pill.className = `status ${msg.status}`;
      if (msg.status === "failed") {
        setStep(current, true);
        toast(msg.error || "Job failed", "error");
        return;
      }
      setStep("ready");
      if (kind === "remove") {
        append("▸ Removed. Going back to Installed…");
        setTimeout(() => (location.href = "/installed"), 1500);
        return;
      }
      try {
        const { data } = await api("GET", `/api/projects/${project}`);
        renderOutputs($("#outputs"), project, data.outputs);
        $("#result").hidden = false;
        toast(`${project} is ready`);
      } catch (_) { /* project gone */ }
    }
  };
  es.onerror = () => { /* browser retries automatically */ };
}

function renderOutputs(container, project, outputs) {
  if (!outputs.length) {
    container.innerHTML = '<div class="dim">No connection details for this template.</div>';
    return;
  }
  container.innerHTML = outputs.map((o) => `
    <div class="out">
      <div class="label">${esc(o.label)}</div>
      <div class="val" data-index="${o.index}">${o.link
        ? `<a href="${esc(o.value)}" target="_blank" rel="noopener">${esc(o.value)}</a>` : esc(o.value)}</div>
      <div class="btns">
        ${o.secret ? `<button class="btn sm ghost" onclick="reveal(this, '${esc(project)}', ${o.index})">Reveal</button>` : ""}
        <button class="btn sm" onclick="copyOutput(this, '${esc(project)}', ${o.index}, ${o.secret})">Copy</button>
      </div>
    </div>`).join("");
}

// ---- project --------------------------------------------------------------------------------
async function projectAction(name, act, btn, body) {
  if (btn) btn.disabled = true;
  try {
    const { data } = await api("POST", `/api/projects/${name}/${act}`, body || {});
    location.href = data.url;
  } catch (e) {
    toast(e.message, "error");
    if (btn) btn.disabled = false;
  }
}

function closeModal() { $("#modal").classList.remove("open"); }

function confirmRemove(name) {
  $("#modal-title").textContent = `Remove ${name}?`;
  $("#modal-body").innerHTML = `
    <p>This stops and removes the containers. Your data volumes are kept unless you tick the box below.</p>
    <label class="toggle"><input type="checkbox" id="del-data">
      <span>Also delete all data and the project folder <span class="dim">(can't be undone)</span></span></label>
    <p class="dim" style="margin:12px 0 0">Storage folders you chose on your computer (e.g. a VM disk)
      are never deleted by spinup. Remove them yourself if you no longer need them.</p>`;
  const ok = $("#modal-ok");
  ok.onclick = () => {
    closeModal();
    projectAction(name, "remove", null, { delete_data: $("#del-data").checked });
  };
  $("#modal").classList.add("open");
}

async function revealValue(name, idx) {
  const { data } = await api("GET", `/api/projects/${name}/outputs/${idx}`);
  return data.value;
}

async function reveal(btn, name, idx) {
  const val = btn.closest(".out").querySelector(".val");
  if (btn.dataset.masked !== undefined) {
    val.innerHTML = btn.dataset.masked;
    delete btn.dataset.masked;
    btn.textContent = "Reveal";
    return;
  }
  try {
    const masked = val.innerHTML;
    val.textContent = await revealValue(name, idx);
    btn.dataset.masked = masked;
    btn.textContent = "Hide";
  } catch (e) { toast(e.message, "error"); }
}

async function copyOutput(btn, name, idx, secret) {
  try {
    const text = secret ? await revealValue(name, idx)
      : btn.closest(".out").querySelector(".val").textContent.trim();
    await navigator.clipboard.writeText(text);
    const old = btn.textContent;
    btn.textContent = "Copied ✓";
    setTimeout(() => (btn.textContent = old), 1400);
  } catch (e) { toast("Copy failed: " + e.message, "error"); }
}

async function loadLogs(name) {
  const box = $("#logs");
  if (!box) return;
  try {
    const { data } = await api("GET", `/api/projects/${name}/logs?tail=300`);
    box.textContent = data.logs.trim() || "No logs yet.";
    box.scrollTop = box.scrollHeight;
  } catch (e) { box.textContent = "Could not load logs: " + e.message; }
}
