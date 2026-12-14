const authView = document.querySelector("#auth-view");
const dashboard = document.querySelector("#dashboard");
const authForm = document.querySelector("#auth-form");
const loginTab = document.querySelector("#login-tab");
const registerTab = document.querySelector("#register-tab");
const authTitle = document.querySelector("#auth-title");
const authSubtitle = document.querySelector("#auth-subtitle");
const authSubmit = document.querySelector("#auth-submit");
const passwordInput = document.querySelector("#auth-password");
const passwordHint = document.querySelector("#password-hint");
const signoutButton = document.querySelector("#signout-button");
const fileInput = document.querySelector("#notes-file");
const dropZone = document.querySelector("#drop-zone");
const uploadMessage = document.querySelector("#upload-message");
const documentList = document.querySelector("#document-list");
const sourceSelect = document.querySelector("#source-document");
const generateForm = document.querySelector("#generate-form");
const generateButton = document.querySelector("#generate-button");
const jobList = document.querySelector("#job-list");
const jobCount = document.querySelector("#job-count");
const reviewPanel = document.querySelector("#review-panel");
const reviewTitle = document.querySelector("#review-title");
const reviewSubtitle = document.querySelector("#review-subtitle");
const reviewStatus = document.querySelector("#review-status");
const critiqueBox = document.querySelector("#critique-box");
const critiqueText = document.querySelector("#critique-text");
const draftPreview = document.querySelector("#draft-preview");
const revisionLabel = document.querySelector("#revision-label");
const reviewActions = document.querySelector("#review-actions");
const revisionForm = document.querySelector("#revision-form");
const revisionFeedback = document.querySelector("#review-feedback");
const reviseButton = document.querySelector("#revise-button");
const approveButton = document.querySelector("#approve-button");
const approvedMessage = document.querySelector("#approved-message");
const downloadButton = document.querySelector("#download-button");
const revisionList = document.querySelector("#revision-list");
const revisionCountLabel = document.querySelector("#revision-count-label");
const toast = document.querySelector("#toast");

const state = {
  token: sessionStorage.getItem("studywise_token"),
  email: sessionStorage.getItem("studywise_email") || "",
  authMode: "login",
  documents: [],
  jobs: [],
  selectedJobId: null,
  pollingJobs: new Set(),
};

let toastTimeout;

function showToast(message, isError = false) {
  toast.textContent = message;
  toast.classList.toggle("error", isError);
  toast.classList.add("show");
  clearTimeout(toastTimeout);
  toastTimeout = setTimeout(() => toast.classList.remove("show"), 3600);
}

async function api(path, options = {}) {
  const headers = new Headers(options.headers || {});
  if (state.token) headers.set("Authorization", `Bearer ${state.token}`);
  const response = await fetch(path, { ...options, headers });
  if (response.status === 401 && state.token) {
    signOut();
    throw new Error("Your session expired. Please sign in again.");
  }
  if (!response.ok) {
    let message = `Request failed (${response.status})`;
    try {
      const body = await response.json();
      message = Array.isArray(body.detail)
        ? body.detail.map((item) => item.msg).join(". ")
        : body.detail || message;
    } catch {
      // Keep the HTTP status message when the response is not JSON.
    }
    throw new Error(message);
  }
  if (response.status === 204) return null;
  const contentType = response.headers.get("content-type") || "";
  return contentType.includes("application/json") ? response.json() : response;
}

function setAuthMode(mode) {
  state.authMode = mode;
  const isRegister = mode === "register";
  loginTab.classList.toggle("active", !isRegister);
  registerTab.classList.toggle("active", isRegister);
  loginTab.setAttribute("aria-selected", String(!isRegister));
  registerTab.setAttribute("aria-selected", String(isRegister));
  authTitle.textContent = isRegister ? "A fresh start" : "Welcome back";
  authSubtitle.textContent = isRegister
    ? "Create your private study space."
    : "Pick up where your curiosity left off.";
  authSubmit.querySelector("span:first-child").textContent = isRegister ? "Create my account" : "Sign in";
  passwordInput.autocomplete = isRegister ? "new-password" : "current-password";
  passwordHint.textContent = isRegister
    ? "Use at least 10 characters."
    : "Your password stays private and secure.";
}

function showSignedIn() {
  authView.classList.add("hidden");
  dashboard.classList.remove("hidden");
  signoutButton.classList.remove("hidden");
  const name = state.email.split("@")[0].replace(/[._-]+/g, " ");
  document.querySelector(".dashboard-heading h1").innerHTML =
    `Good to see you${name ? `, ${escapeHtml(name)}` : ""}<span class="accent-text">.</span>`;
}

function signOut() {
  state.token = null;
  state.email = "";
  state.documents = [];
  state.jobs = [];
  state.selectedJobId = null;
  sessionStorage.removeItem("studywise_token");
  sessionStorage.removeItem("studywise_email");
  authView.classList.remove("hidden");
  dashboard.classList.add("hidden");
  signoutButton.classList.add("hidden");
  reviewPanel.classList.add("hidden");
  authForm.reset();
  setAuthMode("login");
}

function escapeHtml(text) {
  return String(text).replace(/[&<>"']/g, (character) => ({
    "&": "&amp;",
    "<": "&lt;",
    ">": "&gt;",
    '"': "&quot;",
    "'": "&#39;",
  })[character]);
}

async function submitAuth(event) {
  event.preventDefault();
  const email = new FormData(authForm).get("email").toString().trim();
  const password = new FormData(authForm).get("password").toString();
  authSubmit.disabled = true;
  try {
    if (state.authMode === "register") {
      await api("/auth/register", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ email, password }),
      });
    }
    const body = new URLSearchParams({ username: email, password });
    const result = await api("/auth/login", {
      method: "POST",
      headers: { "Content-Type": "application/x-www-form-urlencoded" },
      body,
    });
    state.token = result.access_token;
    state.email = email;
    sessionStorage.setItem("studywise_token", state.token);
    sessionStorage.setItem("studywise_email", email);
    showSignedIn();
    await refreshWorkspace();
    showToast(state.authMode === "register" ? "Your study space is ready." : "Welcome back.");
  } catch (error) {
    showToast(error.message, true);
  } finally {
    authSubmit.disabled = false;
  }
}

function formatDate(value) {
  if (!value) return "";
  return new Intl.DateTimeFormat(undefined, { month: "short", day: "numeric" }).format(new Date(value));
}

function renderDocuments() {
  const selected = sourceSelect.value;
  sourceSelect.replaceChildren();
  const placeholder = document.createElement("option");
  placeholder.value = "";
  placeholder.textContent = state.documents.length ? "Choose your source notes" : "Upload notes to get started";
  sourceSelect.append(placeholder);

  for (const item of state.documents) {
    const option = document.createElement("option");
    option.value = item.id;
    option.textContent = item.filename;
    sourceSelect.append(option);
  }
  if (state.documents.some((item) => item.id === selected)) sourceSelect.value = selected;
  generateButton.disabled = state.documents.length === 0;

  documentList.replaceChildren();
  if (!state.documents.length) {
    const empty = document.createElement("p");
    empty.className = "empty-note";
    empty.textContent = "Your uploaded notes will show up here.";
    documentList.append(empty);
    return;
  }
  for (const item of state.documents) {
    const row = document.createElement("div");
    row.className = `document-row${sourceSelect.value === item.id ? " selected" : ""}`;
    row.tabIndex = 0;
    row.setAttribute("role", "button");
    row.setAttribute("aria-label", `Use ${item.filename} as source notes`);
    row.innerHTML = `<span class="file-icon">MD</span><span class="document-name"></span><span class="document-meta">${formatDate(item.created_at)}</span>`;
    row.querySelector(".document-name").textContent = item.filename;
    const selectDocument = () => {
      sourceSelect.value = item.id;
      renderDocuments();
    };
    row.addEventListener("click", selectDocument);
    row.addEventListener("keydown", (event) => {
      if (event.key === "Enter" || event.key === " ") {
        event.preventDefault();
        selectDocument();
      }
    });
    documentList.append(row);
  }
}

function statusLabel(status) {
  return ({
    pending: "Queued",
    drafting: "Writing",
    reviewing: "Needs your review",
    approved: "Approved",
    failed: "Needs attention",
  })[status] || status;
}

function renderJobs() {
  jobCount.textContent = `${state.jobs.length} ${state.jobs.length === 1 ? "guide" : "guides"}`;
  jobList.replaceChildren();
  if (!state.jobs.length) {
    const empty = document.createElement("div");
    empty.className = "empty-state";
    empty.innerHTML = '<span class="empty-state-icon" aria-hidden="true">✎</span><strong>Your first guide is waiting to happen.</strong><span>Choose a topic above and we’ll take it from there.</span>';
    jobList.append(empty);
    return;
  }
  for (const job of state.jobs) {
    const button = document.createElement("button");
    button.type = "button";
    button.className = `job-card${job.id === state.selectedJobId ? " selected" : ""}`;
    button.dataset.jobId = job.id;
    button.innerHTML = `<span class="job-card-icon" aria-hidden="true">✧</span><span class="job-card-copy"><strong></strong><span></span></span><span class="status-badge"></span>`;
    button.querySelector(".job-card-copy strong").textContent = job.topic;
    button.querySelector(".job-card-copy span").textContent = `${job.audience} · ${formatDate(job.created_at)}`;
    const badge = button.querySelector(".status-badge");
    badge.textContent = statusLabel(job.status);
    badge.classList.add(job.status);
    button.addEventListener("click", () => selectJob(job.id));
    jobList.append(button);
  }
}

function updateReview(job, options = {}) {
  if (!job) {
    reviewPanel.classList.add("hidden");
    return;
  }
  reviewPanel.classList.remove("hidden");
  reviewTitle.textContent = job.topic;
  reviewSubtitle.textContent = `Prepared for ${job.audience}`;
  reviewStatus.textContent = statusLabel(job.status);
  reviewStatus.className = `status-badge ${job.status}`;
  draftPreview.textContent = job.draft || (job.status === "failed" ? job.error : "Your guide is being prepared…");
  revisionLabel.textContent = `REVISION ${job.revision_count}`;
  critiqueText.textContent = job.critique || "";
  critiqueBox.classList.toggle("hidden", !job.critique);
  reviewActions.classList.toggle("hidden", job.status !== "reviewing");
  approvedMessage.classList.toggle("hidden", job.status !== "approved");
  revisionFeedback.value = "";
  if (job.status === "reviewing" && job.revision_count >= 2) {
    reviseButton.disabled = true;
    reviseButton.title = "The maximum of two revisions has been reached.";
  } else {
    reviseButton.disabled = false;
    reviseButton.removeAttribute("title");
  }
  if (options.loadHistory !== false) loadRevisions(job.id);
  if (options.scroll) reviewPanel.scrollIntoView({ behavior: "smooth", block: "start" });
}

async function loadRevisions(jobId) {
  try {
    const revisions = await api(`/jobs/${jobId}/revisions`);
    if (state.selectedJobId !== jobId) return;
    revisionCountLabel.textContent = `(${revisions.length})`;
    revisionList.replaceChildren();
    for (const revision of revisions) {
      const item = document.createElement("div");
      item.className = "revision-item";
      const heading = document.createElement("strong");
      heading.textContent = `Draft ${revision.revision_number || 1} · ${formatDate(revision.created_at)}`;
      item.append(heading);
      if (revision.critique) {
        const critique = document.createElement("p");
        critique.textContent = revision.critique;
        item.append(critique);
      }
      const details = document.createElement("details");
      const summary = document.createElement("summary");
      summary.textContent = "View draft";
      const draft = document.createElement("pre");
      draft.textContent = revision.draft;
      details.append(summary, draft);
      item.append(details);
      revisionList.append(item);
    }
  } catch (error) {
    showToast(error.message, true);
  }
}

async function refreshWorkspace() {
  const [documents, jobs] = await Promise.all([api("/documents"), api("/jobs")]);
  state.documents = documents;
  state.jobs = jobs;
  renderDocuments();
  renderJobs();
  const selected = state.jobs.find((job) => job.id === state.selectedJobId)
    || state.jobs.find((job) => job.status === "reviewing")
    || state.jobs[0];
  if (selected) {
    state.selectedJobId = selected.id;
    renderJobs();
    updateReview(selected);
    if (["pending", "drafting"].includes(selected.status)) pollJob(selected.id);
  } else {
    state.selectedJobId = null;
    updateReview(null);
  }
}

async function selectJob(jobId) {
  state.selectedJobId = jobId;
  renderJobs();
  try {
    const job = await api(`/jobs/${jobId}`);
    updateReview(job, { scroll: true });
    if (["pending", "drafting"].includes(job.status)) pollJob(jobId);
  } catch (error) {
    showToast(error.message, true);
  }
}

async function pollJob(jobId) {
  if (state.pollingJobs.has(jobId)) return;
  state.pollingJobs.add(jobId);
  try {
    for (let attempt = 0; attempt < 120; attempt += 1) {
      await new Promise((resolve) => setTimeout(resolve, 1500));
      if (state.selectedJobId !== jobId) return;
      const job = await api(`/jobs/${jobId}`);
      state.jobs = state.jobs.map((item) => item.id === job.id ? job : item);
      renderJobs();
      updateReview(job, { loadHistory: false });
      if (!["pending", "drafting"].includes(job.status)) {
        showToast(job.status === "failed" ? "Guide generation failed. Open the guide to see the details." : "Your first draft is ready to review.");
        return;
      }
    }
    showToast("This is taking longer than expected. Select the guide to check its status.", true);
  } catch (error) {
    showToast(error.message, true);
  } finally {
    state.pollingJobs.delete(jobId);
  }
}

async function uploadFile(file) {
  if (!file) return;
  uploadMessage.textContent = "";
  uploadMessage.classList.remove("error");
  const body = new FormData();
  body.append("file", file);
  try {
    const uploaded = await api("/documents", { method: "POST", body });
    state.documents.unshift(uploaded);
    renderDocuments();
    sourceSelect.value = uploaded.id;
    renderDocuments();
    uploadMessage.textContent = `${uploaded.filename} is ready to use.`;
    showToast("Notes added to your library.");
    fileInput.value = "";
  } catch (error) {
    uploadMessage.textContent = error.message;
    uploadMessage.classList.add("error");
    showToast(error.message, true);
  }
}

async function createGuide(event) {
  event.preventDefault();
  const form = new FormData(generateForm);
  generateButton.disabled = true;
  const oldText = generateButton.innerHTML;
  generateButton.textContent = "Preparing your draft…";
  try {
    const job = await api("/jobs", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        document_id: form.get("document_id"),
        topic: form.get("topic").toString().trim(),
        audience: form.get("audience"),
      }),
    });
    state.jobs.unshift(job);
    state.selectedJobId = job.id;
    renderJobs();
    updateReview(job, { scroll: true });
    pollJob(job.id);
  } catch (error) {
    showToast(error.message, true);
  } finally {
    generateButton.innerHTML = oldText;
    generateButton.disabled = state.documents.length === 0;
  }
}

async function reviewJob(decision, feedback = "") {
  const jobId = state.selectedJobId;
  const button = decision === "approve" ? approveButton : reviseButton;
  button.disabled = true;
  try {
    const job = await api(`/jobs/${jobId}/review`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ decision, feedback }),
    });
    state.jobs = state.jobs.map((item) => item.id === job.id ? job : item);
    renderJobs();
    updateReview(job);
    showToast(decision === "approve" ? "Guide approved. It’s ready to download." : "Revision requested. Your updated draft is on its way.");
  } catch (error) {
    showToast(error.message, true);
    button.disabled = false;
  }
}

async function downloadGuide() {
  if (!state.selectedJobId) return;
  try {
    const response = await api(`/jobs/${state.selectedJobId}/download`);
    const blob = await response.blob();
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = `study-guide-${state.selectedJobId}.md`;
    document.body.append(link);
    link.click();
    link.remove();
    URL.revokeObjectURL(url);
  } catch (error) {
    showToast(error.message, true);
  }
}

loginTab.addEventListener("click", () => setAuthMode("login"));
registerTab.addEventListener("click", () => setAuthMode("register"));
authForm.addEventListener("submit", submitAuth);
signoutButton.addEventListener("click", signOut);
fileInput.addEventListener("change", () => uploadFile(fileInput.files[0]));
sourceSelect.addEventListener("change", renderDocuments);
generateForm.addEventListener("submit", createGuide);
revisionForm.addEventListener("submit", (event) => {
  event.preventDefault();
  const feedback = revisionFeedback.value.trim();
  if (!feedback) {
    showToast("Add a little feedback so the revision knows what to change.", true);
    revisionFeedback.focus();
    return;
  }
  reviewJob("revise", feedback);
});
approveButton.addEventListener("click", () => reviewJob("approve"));
downloadButton.addEventListener("click", downloadGuide);

for (const eventName of ["dragenter", "dragover"]) {
  dropZone.addEventListener(eventName, (event) => {
    event.preventDefault();
    dropZone.classList.add("drag-over");
  });
}
for (const eventName of ["dragleave", "drop"]) {
  dropZone.addEventListener(eventName, (event) => {
    event.preventDefault();
    dropZone.classList.remove("drag-over");
  });
}
dropZone.addEventListener("drop", (event) => uploadFile(event.dataTransfer.files[0]));

if (state.token) {
  showSignedIn();
  refreshWorkspace().catch((error) => showToast(error.message, true));
}
