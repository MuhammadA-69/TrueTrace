const state = { caseId: null, caseData: null, actors: [], simulatedOffline: false };
const $ = (selector) => document.querySelector(selector);

function escapeHtml(value = "") {
  return String(value).replace(/[&<>'"]/g, (character) => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", "'": "&#39;", '"': "&quot;"
  })[character]);
}

function formatBytes(bytes) {
  if (bytes === 0) return "0 B";
  const units = ["B", "KB", "MB", "GB"];
  const index = Math.min(Math.floor(Math.log(bytes) / Math.log(1024)), units.length - 1);
  return `${(bytes / 1024 ** index).toFixed(index ? 1 : 0)} ${units[index]}`;
}

function formatTime(value) {
  return new Intl.DateTimeFormat(undefined, { dateStyle: "medium", timeStyle: "short" }).format(new Date(value));
}

function toast(message) {
  const element = $("#toast");
  element.textContent = message;
  element.classList.add("show");
  clearTimeout(toast.timer);
  toast.timer = setTimeout(() => element.classList.remove("show"), 3200);
}

async function api(url, options = {}) {
  const response = await fetch(url, options);
  if (!response.ok) {
    const payload = await response.json().catch(() => ({}));
    throw new Error(payload.detail || `Request failed (${response.status})`);
  }
  return response.json();
}

function actorOptions(selected = "") {
  return state.actors.map((actor) => `<option value="${escapeHtml(actor.id)}" ${actor.id === selected ? "selected" : ""}>${escapeHtml(actor.name)} — ${escapeHtml(actor.role)}</option>`).join("");
}

function renderEvidence(items) {
  const container = $("#evidenceList");
  if (!items.length) {
    container.innerHTML = `<div class="empty-state"><strong>No evidence collected yet</strong>Select “Collect evidence” to create the first signed record.</div>`;
    return;
  }
  container.innerHTML = items.map((item) => {
    const extension = (item.media_type || "file").split("/").pop().replace("plain", "txt").slice(0, 5);
    const changed = item.integrity_status === "changed";
    return `<article class="evidence-item">
      <div class="file-icon">${escapeHtml(extension)}</div>
      <div>
        <p class="file-name">${escapeHtml(item.public_label)}</p>
        <div class="file-meta"><span>${formatBytes(item.size_bytes)}</span><span>${escapeHtml(item.sensitivity)}</span><span>${formatTime(item.collected_at)}</span><span class="state-pill ${changed ? "changed" : ""}">${changed ? "Change detected" : "Protected"}</span></div>
        <code class="hash" title="${escapeHtml(item.sha256)}">SHA-256 ${escapeHtml(item.sha256)}</code>
      </div>
      <div class="item-actions">
        <button class="mini-button verify-button" type="button" data-id="${item.id}">Verify</button>
        <a class="mini-button" href="/api/evidence/${item.id}/download?actor_id=analyst-zainab">Download</a>
      </div>
    </article>`;
  }).join("");
  container.querySelectorAll(".verify-button").forEach((button) => button.addEventListener("click", () => openVerify(button.dataset.id)));
}

function renderEvents(events) {
  const container = $("#eventList");
  if (!events.length) {
    container.innerHTML = `<li><span class="timeline-dot"></span><strong>Custody begins at collection</strong><p>The first signed event will appear here.</p></li>`;
    return;
  }
  container.innerHTML = events.map((event) => `<li>
    <span class="timeline-dot"></span>
    <time>${formatTime(event.occurred_at)}</time>
    <strong>${escapeHtml(event.action.replaceAll("_", " "))} · ${escapeHtml(event.actor_name)}</strong>
    <p>${escapeHtml(event.notes)}</p>
  </li>`).join("");
}

function renderReview(items) {
  const container = $("#reviewList");
  $("#reviewCount").textContent = `${items.length} item${items.length === 1 ? "" : "s"}`;
  if (!items.length) {
    container.innerHTML = `<div class="empty-state"><strong>Nothing to review yet</strong>Collect evidence in the case workspace first.</div>`;
    return;
  }
  container.innerHTML = items.map((item) => {
    const changed = item.integrity_status === "changed";
    return `<article class="review-item">
      <div><span class="state-pill ${changed ? "changed" : ""}">${changed ? "Review required" : "Ready to verify"}</span><strong>${escapeHtml(item.public_label)}</strong><code class="hash">${escapeHtml(item.sha256)}</code></div>
      <button class="button button-secondary review-verify-button" type="button" data-id="${item.id}">Run check</button>
    </article>`;
  }).join("");
  container.querySelectorAll(".review-verify-button").forEach((button) => button.addEventListener("click", () => openVerify(button.dataset.id)));
}

function renderReports(current) {
  $("#reportsPdfLink").href = `/api/cases/${current.id}/report.pdf`;
  $("#reportsBundleLink").href = `/api/cases/${current.id}/bundle.zip?actor_id=analyst-zainab`;
  $("#reportsReceiptLink").href = `/api/cases/${current.id}/checkpoint-receipt.json`;
}

function switchWorkspace(viewId) {
  document.querySelectorAll(".workspace-view").forEach((view) => { view.hidden = view.id !== viewId; });
  const tabs = [...document.querySelectorAll(".category-tab")];
  tabs.forEach((tab) => {
    const active = tab.dataset.view === viewId;
    tab.classList.toggle("active", active);
    tab.setAttribute("aria-selected", String(active));
    tab.tabIndex = active ? 0 : -1;
  });
  const selectedIndex = Math.max(0, tabs.findIndex((tab) => tab.dataset.view === viewId));
  document.querySelector(".nav-pill-group").style.setProperty("--tab-index", selectedIndex);
}

async function loadCase(caseId) {
  const current = await api(`/api/cases/${caseId}`);
  state.caseId = current.id;
  state.caseData = current;
  $("#caseReference").textContent = current.reference;
  $("#caseTitle").textContent = current.title;
  $("#caseSummary").textContent = current.summary;
  $("#evidenceCount").textContent = current.evidence.length;
  $("#custodyCount").textContent = current.events.length;
  $("#reportLink").href = `/api/cases/${current.id}/report.pdf`;
  $("#bundleLink").href = `/api/cases/${current.id}/bundle.zip?actor_id=analyst-zainab`;
  $("#receiptLink").href = `/api/cases/${current.id}/checkpoint-receipt.json`;
  const changed = current.evidence.some((item) => item.integrity_status === "changed");
  const integrityCard = document.querySelector(".integrity-card");
  integrityCard.classList.toggle("changed", changed);
  $("#integrityStatus").textContent = changed ? "Review required" : current.evidence.length ? "Protected" : "Waiting";
  $("#integrityDetail").textContent = changed ? "a verification failed" : current.evidence.length ? "no recorded changes" : "collect the first item";
  renderEvidence(current.evidence);
  renderEvents(current.events);
  renderReview(current.evidence);
  renderReports(current);
  $("#reviewCaseTitle").textContent = current.title;
  $("#loadingState").hidden = true;
  const activeTab = document.querySelector(".category-tab.active");
  switchWorkspace(activeTab?.dataset.view || "caseWorkspace");
}

function updateNetworkState() {
  const offline = state.simulatedOffline || !navigator.onLine;
  const badge = $("#networkBadge");
  badge.classList.toggle("offline", offline);
  badge.classList.toggle("online", !offline);
  badge.innerHTML = `<span></span>${offline ? "Offline — collecting locally" : "Online"}`;
  $("#offlineToggle").textContent = state.simulatedOffline ? "Return online" : "Simulate offline";
}

function updateThemeButton() {
  const dark = document.documentElement.dataset.theme === "dark";
  $("#themeToggle").setAttribute("aria-label", dark ? "Switch to light mode" : "Switch to dark mode");
  $("#themeToggle").setAttribute("aria-checked", String(dark));
  document.querySelector('meta[name="theme-color"]').setAttribute("content", dark ? "#111111" : "#ffffff");
}

async function refreshQueueCount() {
  const items = await api("/api/sync-queue");
  $("#queueCount").textContent = items.length;
  return items;
}

async function uploadEvidence(item, capturedOffline = false) {
  const form = new FormData();
  form.append("file", item.file, item.filename || item.file.name);
  form.append("collector_id", item.collectorId);
  form.append("source_note", item.sourceNote);
  form.append("public_label", item.publicLabel);
  form.append("sensitivity", item.sensitivity);
  form.append("captured_offline", String(capturedOffline));
  return api(`/api/cases/${item.caseId}/evidence`, { method: "POST", body: form });
}

async function syncQueue() {
  if (state.simulatedOffline || !navigator.onLine) {
    toast("Return online before synchronizing queued evidence.");
    return;
  }
  const items = await refreshQueueCount();
  if (!items.length) {
    toast("The offline queue is already empty.");
    return;
  }
  const result = await api("/api/sync", { method: "POST" });
  await refreshQueueCount();
  if (result.synced) {
    toast(`${result.synced} offline item${result.synced === 1 ? "" : "s"} synchronized; a new signed checkpoint was issued.`);
    await loadCase(state.caseId);
  }
}

function openVerify(evidenceId) {
  $("#verifyEvidenceId").value = evidenceId;
  $("#comparisonFile").value = "";
  $("#verifyResult").hidden = true;
  $("#verifyDialog").showModal();
}

async function initialize() {
  updateThemeButton();
  if ("serviceWorker" in navigator) navigator.serviceWorker.register("/static/sw.js").catch(() => {});
  state.actors = await api("/api/actors");
  $("#collectorId").innerHTML = actorOptions("collector-ade");
  $("#verifierId").innerHTML = actorOptions("analyst-zainab");
  const cases = await api("/api/cases");
  if (!cases.length) throw new Error("No case could be loaded");
  await loadCase(cases[0].id);
  await refreshQueueCount();
  updateNetworkState();
}

$("#collectButton").addEventListener("click", () => $("#collectDialog").showModal());
$("#newCaseButton").addEventListener("click", () => $("#newCaseDialog").showModal());
$("#syncButton").addEventListener("click", syncQueue);
$("#offlineToggle").addEventListener("click", () => { state.simulatedOffline = !state.simulatedOffline; updateNetworkState(); });
$("#themeToggle").addEventListener("click", () => {
  const next = document.documentElement.dataset.theme === "dark" ? "light" : "dark";
  document.documentElement.dataset.theme = next;
  localStorage.setItem("truetrace-theme", next);
  updateThemeButton();
});
document.querySelectorAll(".category-tab").forEach((tab) => tab.addEventListener("click", () => switchWorkspace(tab.dataset.view)));
window.addEventListener("online", updateNetworkState);
window.addEventListener("offline", updateNetworkState);

$("#collectForm").addEventListener("submit", async (event) => {
  event.preventDefault();
  const formElement = event.currentTarget;
  if (event.submitter?.value === "cancel") { $("#collectDialog").close(); return; }
  const form = new FormData(formElement);
  const file = form.get("file");
  if (!(file instanceof File) || !file.size) return;
  const item = {
    caseId: state.caseId, file, filename: file.name, collectorId: form.get("collector_id"),
    sourceNote: form.get("source_note"), publicLabel: form.get("public_label"), sensitivity: form.get("sensitivity")
  };
  try {
    const capturedOffline = state.simulatedOffline || !navigator.onLine;
    await uploadEvidence(item, capturedOffline);
    formElement.reset();
    $("#collectorId").innerHTML = actorOptions("collector-ade");
    $("#collectDialog").close();
    toast(capturedOffline
      ? "Evidence hashed and signed on this device; synchronization is pending."
      : "Evidence hashed, signed and added to the custody chain.");
    await loadCase(state.caseId);
    await refreshQueueCount();
  } catch (error) { toast(error.message); }
});

$("#verifyForm").addEventListener("submit", async (event) => {
  event.preventDefault();
  if (event.submitter?.value === "cancel") { $("#verifyDialog").close(); return; }
  const form = new FormData();
  const comparison = $("#comparisonFile").files[0];
  if (comparison) form.append("comparison_file", comparison);
  form.append("actor_id", $("#verifierId").value);
  const resultElement = $("#verifyResult");
  try {
    const result = await api(`/api/evidence/${$("#verifyEvidenceId").value}/verify`, { method: "POST", body: form });
    resultElement.hidden = false;
    resultElement.classList.toggle("failed", !result.unchanged);
    resultElement.innerHTML = result.unchanged
      ? `<strong>No change detected.</strong><br>The file, signed manifest and ${result.custody.events_checked} custody event${result.custody.events_checked === 1 ? "" : "s"} are consistent.`
      : `<strong>Change detected.</strong><br>Expected ${result.file.expected_size} bytes but checked ${result.file.actual_size}. Changed chunks: ${result.file.changed_chunks.length ? result.file.changed_chunks.join(", ") : "record or signature failure"}.`;
    if (!comparison) await loadCase(state.caseId);
  } catch (error) { toast(error.message); }
});

$("#newCaseForm").addEventListener("submit", async (event) => {
  event.preventDefault();
  const formElement = event.currentTarget;
  if (event.submitter?.value === "cancel") { $("#newCaseDialog").close(); return; }
  const form = new FormData(formElement);
  try {
    const created = await api("/api/cases", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ title: form.get("title"), summary: form.get("summary"), actor_id: "collector-ade" })
    });
    formElement.reset();
    $("#newCaseDialog").close();
    toast("New case created.");
    await loadCase(created.id);
  } catch (error) { toast(error.message); }
});

initialize().catch((error) => { $("#loadingState").textContent = `TrueTrace could not start: ${error.message}`; });
