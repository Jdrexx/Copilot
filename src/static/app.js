const byId = (id) => document.getElementById(id);
const form = byId("analysis-form");
const workspaces = byId("workspaces");
const versions = byId("versions");
const status = byId("status");
let editingWorkspace = null;
let analyzedSource = null;
let choiceRequest = 0;
let analysisRequest = 0;

const sample = {
  company: "Northwind Transit",
  role: "Platform Engineer",
  resume:
    "Built Python jobs for transit alerts and monitored them on Linux.\nMaintained PostgreSQL tables and wrote deployment workflows in GitHub Actions.\nLearning Kubernetes through an introductory course.",
  job_description:
    "Automate transit services with Python and manage PostgreSQL.\nMaintain CI/CD workflows and operate Kubernetes clusters on AWS.",
};

async function api(path, method = "GET", body) {
  const response = await fetch(path, {
    method,
    headers:
      body === undefined ? undefined : { "Content-Type": "application/json" },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  if (!response.ok) {
    const error = await response.json().catch(() => ({}));
    throw new Error(
      typeof error.detail === "string"
        ? error.detail
        : "Check your input and try again.",
    );
  }
  return response.status === 204 ? null : response.json();
}

function showError(error) {
  status.textContent = error.message;
}

function inputSource() {
  return {
    company: byId("company").value.trim() || "Target Company",
    role: byId("role").value.trim() || "Target Role",
    resume: byId("resume").value.trim(),
    job_description: byId("job-description").value.trim(),
  };
}

function setSource(source) {
  for (const [key, value] of Object.entries(source))
    byId(key.replace("_", "-")).value = value;
}

function appendText(parent, tag, text, className) {
  const element = document.createElement(tag);
  element.textContent = text;
  if (className) element.className = className;
  parent.append(element);
  return element;
}

function renderAnalysis(data, savedDraft) {
  byId("results").hidden = false;
  byId("save-new").hidden = !editingWorkspace;
  const method = data.scoring;
  byId("score").textContent = method.considered
    ? data.match_score +
      "% recognized skill overlap · " +
      method.matched +
      " of " +
      method.considered +
      " job skills have affirmative resume evidence."
    : "The job description contains no skills from the matching vocabulary.";
  const requirements = byId("requirements");
  requirements.replaceChildren();
  for (const row of data.requirements) {
    const labels = {
      matched: "evidenced",
      limited: "limited evidence",
      missing: "no evidence",
    };
    const item = appendText(
      requirements,
      "li",
      row.skill + " · " + labels[row.status],
    );
    item.title = row.quote.text;
  }

  const suggestions = byId("suggestions");
  suggestions.replaceChildren();
  const drafts = savedDraft?.bullets ?? data.suggested_bullets;
  // Several matched skills can cite the same source line. Keep one editor for that line.
  const unique = new Map();
  for (const item of data.suggestions) {
    if (!unique.has(item.draft)) unique.set(item.draft, []);
    unique.get(item.draft).push(item);
  }
  const groups = [...unique.values()];
  for (
    let index = 0;
    index < Math.max(drafts.length, groups.length, 1);
    index++
  ) {
    const panel = appendText(suggestions, "div", "", "evidence");
    const citations = groups[index] ?? [];
    if (citations.length) {
      appendText(
        panel,
        "p",
        "Resume evidence · " + citations[0].resume_evidence.text,
      );
      for (const item of citations)
        appendText(
          panel,
          "p",
          "Job requirement (" + item.skill + ") · " + item.requirement.text,
        );
    }
    const label = appendText(panel, "label", "Draft bullet " + (index + 1));
    const editor = appendText(label, "textarea", "", "bullet");
    editor.rows = 2;
    editor.maxLength = 4000;
    editor.value = drafts[index] ?? "";
  }
  byId("cover-letter").value = savedDraft?.cover_letter ?? data.cover_letter;
}

async function analyze(source, savedDraft, versionSelection) {
  const request = ++analysisRequest;
  const data = await api("/api/analyze?persist=false", "POST", source);
  if (
    request !== analysisRequest ||
    (versionSelection && versionSelection !== choiceRequest)
  )
    return;
  analyzedSource = source;
  renderAnalysis(data, savedDraft);
}

function option(select, value, text) {
  select.append(new Option(text, value));
}

async function refreshWorkspaces(selectedId = "") {
  const data = await api("/api/workspaces");
  workspaces.replaceChildren(new Option("Choose a workspace", ""));
  for (const item of data.workspaces)
    option(workspaces, item.id, item.role + " · " + item.company);
  workspaces.value = selectedId;
}

async function refreshVersions(workspaceId, selectedVersion = "") {
  const request = ++choiceRequest;
  versions.replaceChildren(new Option("Choose a version", ""));
  versions.disabled = true;
  byId("delete").disabled = !workspaceId;
  byId("export").hidden = true;
  if (!workspaceId) return;
  const data = await api("/api/workspaces/" + workspaceId);
  if (request !== choiceRequest) return;
  for (const item of data.versions)
    option(
      versions,
      item.version,
      "Version " +
        item.version +
        " · " +
        new Date(item.created_at).toLocaleString(),
    );
  versions.disabled = false;
  versions.value = selectedVersion;
  if (selectedVersion) updateExport(workspaceId, selectedVersion);
}

function updateExport(workspace, version) {
  const path = "/api/workspaces/" + workspace + "/versions/" + version;
  byId("export").href = path + "/export";
  byId("export").hidden = false;
  return path;
}

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  status.textContent = "Analyzing…";
  try {
    await analyze(inputSource());
    status.textContent = "Analysis ready. Review the evidence before saving.";
  } catch (error) {
    showError(error);
  }
});

byId("demo").addEventListener("click", () => {
  editingWorkspace = null;
  byId("selected").textContent = "";
  setSource(sample);
  form.requestSubmit();
});

async function save(asNew) {
  if (JSON.stringify(analyzedSource) !== JSON.stringify(inputSource())) {
    throw new Error(
      "Analyze the updated resume and job description before saving.",
    );
  }
  const draft = {
    bullets: [...document.querySelectorAll(".bullet")].map((item) =>
      item.value.trim(),
    ),
    cover_letter: byId("cover-letter").value,
  };
  const id = asNew ? null : editingWorkspace;
  const path = id ? "/api/workspaces/" + id + "/versions" : "/api/workspaces";
  const saved = await api(path, "POST", { source: analyzedSource, draft });
  editingWorkspace = saved.id;
  byId("save-new").hidden = false;
  await refreshWorkspaces(saved.id);
  await refreshVersions(saved.id, saved.version);
  status.textContent = "Version " + saved.version + " saved locally.";
}

byId("save").addEventListener("click", () => save(false).catch(showError));
byId("save-new").addEventListener("click", () => save(true).catch(showError));
workspaces.addEventListener("change", () =>
  refreshVersions(workspaces.value).catch(showError),
);
versions.addEventListener("change", async () => {
  if (!versions.value) {
    byId("export").hidden = true;
    return;
  }
  const request = ++choiceRequest;
  const workspace = workspaces.value;
  const version = versions.value;
  try {
    const saved = await api(updateExport(workspace, version));
    if (request !== choiceRequest) return;
    editingWorkspace = workspace;
    setSource(saved.source);
    await analyze(saved.source, saved.draft, request);
    if (request !== choiceRequest) return;
    byId("selected").textContent =
      "Editing " + saved.source.role + " at " + saved.source.company + ".";
    status.textContent =
      "Loaded version " + version + ". Saving adds a new version.";
  } catch (error) {
    showError(error);
  }
});
byId("delete").addEventListener("click", async () => {
  if (
    !workspaces.value ||
    !window.confirm("Delete this workspace and every saved version?")
  )
    return;
  try {
    const id = workspaces.value;
    await api("/api/workspaces/" + id, "DELETE");
    if (String(editingWorkspace) === id) {
      editingWorkspace = null;
      analyzedSource = null;
      analysisRequest++;
      setSource({ company: "", role: "", resume: "", job_description: "" });
      byId("results").hidden = true;
      byId("selected").textContent = "";
    }
    await refreshWorkspaces();
    await refreshVersions("");
    status.textContent = "Workspace deleted.";
  } catch (error) {
    showError(error);
  }
});

refreshWorkspaces().catch(showError);
