document.querySelectorAll("[data-workspace-filter]").forEach((section) => {
  const controls = section.querySelector("[data-filter-controls]");
  if (!controls) return;

  const list = section.querySelector("[data-filter-list]");
  const empty = section.querySelector("[data-filter-empty]");
  const results = section.querySelector("[data-results]");
  const buttons = [...controls.querySelectorAll("[data-filter]")];
  const search = controls.querySelector("[data-search]");
  const sort = controls.querySelector("[data-sort]");
  const items = [...list.querySelectorAll("[data-filter-item]")];
  let activeStatus = "all";

  function filter() {
    const term = search?.value.trim().toLocaleLowerCase() || "";
    let count = 0;

    for (const item of items) {
      const statusMatches = activeStatus === "all" || item.dataset.status === activeStatus;
      const searchMatches = !term || item.dataset.searchValue.toLocaleLowerCase().includes(term);
      item.hidden = !statusMatches || !searchMatches;
      if (!item.hidden) count += 1;
    }

    empty.hidden = count !== 0;
    results.textContent = `${count} ${count === 1 ? list.dataset.singular : list.dataset.plural}`;
  }

  for (const button of buttons) {
    button.addEventListener("click", () => {
      activeStatus = button.dataset.filter;
      for (const choice of buttons) {
        choice.setAttribute("aria-pressed", String(button === choice));
      }
      filter();
    });
  }

  search?.addEventListener("input", filter);
  sort?.addEventListener("change", () => {
    const compare = sort.value === "recent"
      ? (a, b) => b.dataset.recent.localeCompare(a.dataset.recent)
      : (a, b) => Number(a.dataset.rank) - Number(b.dataset.rank);
    list.append(...items.slice().sort(compare));
  });

  controls.hidden = false;
});

document.querySelectorAll("[data-workspace-confirm]").forEach((form) => {
  form.addEventListener("submit", (event) => {
    if (!window.confirm(form.dataset.workspaceConfirm)) event.preventDefault();
  });
});

const upload = document.querySelector("[data-upload-form]");
if (upload) {
  const input = upload.elements.resume_file;
  const zone = upload.querySelector("[data-upload-drop]");
  const status = upload.querySelector("[data-upload-status]");

  zone.querySelector(".workspace-drop-hint").hidden = false;
  function showSelection() {
    const file = input.files[0];
    status.hidden = !file;
    status.textContent = file ? file.name : "";
  }

  input.addEventListener("change", showSelection);
  for (const event of ["dragenter", "dragover"]) {
    input.addEventListener(event, (drag) => {
      drag.preventDefault();
      zone.classList.add("is-dragging");
    });
  }
  input.addEventListener("dragleave", () => zone.classList.remove("is-dragging"));
  input.addEventListener("drop", (event) => {
    event.preventDefault();
    zone.classList.remove("is-dragging");
    if (event.dataTransfer.files.length !== 1) {
      input.value = "";
      status.hidden = false;
      status.textContent = "Choose one PDF at a time.";
      return;
    }
    input.files = event.dataTransfer.files;
    showSelection();
  });
}

const draft = document.querySelector("[data-job-draft]");
const preview = document.querySelector("[data-job-preview]");
if (draft && preview) {
  const previewEls = [...preview.querySelectorAll("[data-preview]")];
  const defaultText = previewEls.map((el) => el.textContent);
  const skillsList = preview.querySelector("[data-preview-skills]");
  const evidencePreview = preview.querySelector("[data-evidence-preview]");
  const { evidence_prompt: prompt, evidence_criteria: criteria } = draft.elements;

  function previewJob() {
    previewEls.forEach((el, index) => {
      const value = draft.elements.namedItem(el.dataset.preview)?.value.trim();
      el.textContent = value || defaultText[index];
      el.hidden = !el.textContent;
    });

    if (prompt && criteria) {
      prompt.required = Boolean(criteria.value.trim());
      criteria.required = Boolean(prompt.value.trim());
    }
    if (evidencePreview) {
      evidencePreview.hidden = !evidencePreview.querySelector("[data-preview]:not([hidden])");
    }

    const skills = draft.elements.skills_required.value.split(",").map((skill) => skill.trim()).filter(Boolean);
    const tags = [...new Set(skills)].slice(0, 10).map((skill) => {
      const tag = document.createElement("span");
      tag.textContent = skill;
      return tag;
    });
    skillsList.replaceChildren(...tags);
    skillsList.hidden = !tags.length;
  }

  previewJob();
  preview.hidden = false;
  draft.addEventListener("input", previewJob);
}

const application = document.querySelector("[data-application-draft]");
const summary = document.querySelector("[data-application-summary]");
if (application && summary) {
  const resumeLabel = summary.querySelector("[data-selected-resume]");
  const coverStatus = summary.querySelector("[data-cover-status]");
  const response = application.elements.evidence_response;
  const evidenceCount = application.querySelector("[data-evidence-count]");
  const evidenceStatus = summary.querySelector("[data-evidence-status]");

  function updateSummary() {
    const selected = application.querySelector("[name='resume_id']:checked");
    resumeLabel.textContent = selected?.dataset.resumeLabel || "Choose a résumé";
    coverStatus.textContent = application.elements.cover_letter.value.trim() ? "Included" : "Optional";
    if (response && evidenceStatus && evidenceCount) {
      evidenceStatus.textContent = response.value.trim() ? "Included" : "Required";
      evidenceCount.textContent = `${response.value.length.toLocaleString()} / ${response.maxLength.toLocaleString()} characters`;
      evidenceCount.hidden = false;
    }
  }

  application.addEventListener("input", updateSummary);
  updateSummary();
  summary.hidden = false;
}

document.querySelectorAll("[data-evidence-review]").forEach((form) => {
  const decision = form.elements.status;
  const rating = form.elements.evidence_rating;

  function syncRating() {
    rating.required = decision.value === "shortlisted" || decision.value === "rejected";
  }

  decision.addEventListener("change", syncRating);
  syncRating();
});

const openedApplication = document.getElementById(location.hash.slice(1));
if (openedApplication?.matches(".workspace-dossier--structured")) openedApplication.open = true;
