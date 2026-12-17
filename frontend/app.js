const state = {
  sessionId: null,
  isBusy: false,
  editingStepId: null,
};

const el = {
  chatMessages: document.getElementById("chatMessages"),
  typingIndicator: document.getElementById("typingIndicator"),
  suggestionsBar: document.getElementById("suggestionsBar"),
  chatForm: document.getElementById("chatForm"),
  userInput: document.getElementById("userInput"),
  sendBtn: document.getElementById("sendBtn"),
  restartBtn: document.getElementById("restartBtn"),
  progressPhase: document.getElementById("progressPhase"),
  progressLabel: document.getElementById("progressLabel"),
  progressFill: document.getElementById("progressFill"),
  recordedAnswersList: document.getElementById("recordedAnswersList"),
  answersEmptyHint: document.getElementById("answersEmptyHint"),
  courseResultsSection: document.getElementById("courseResultsSection"),
  profileSummaryBox: document.getElementById("profileSummaryBox"),
  courseCardsContainer: document.getElementById("courseCardsContainer"),
  collegeResultsSection: document.getElementById("collegeResultsSection"),
  collegeMetaNotice: document.getElementById("collegeMetaNotice"),
  collegeCardsContainer: document.getElementById("collegeCardsContainer"),
  editModal: document.getElementById("editModal"),
  editModalLabel: document.getElementById("editModalLabel"),
  editModalInput: document.getElementById("editModalInput"),
  editModalError: document.getElementById("editModalError"),
  editCancelBtn: document.getElementById("editCancelBtn"),
  editSaveBtn: document.getElementById("editSaveBtn"),
};

function escapeHtml(str) {
  return String(str ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

function appendBubble(sender, text, isError = false) {
  const row = document.createElement("div");
  row.className = `msg-row ${sender}${isError ? " error" : ""}`;

  const avatar = document.createElement("div");
  avatar.className = `avatar ${sender === "bot" ? "bot-avatar" : "user-avatar"}`;
  avatar.textContent = sender === "bot" ? "CC" : "You";

  const bubble = document.createElement("div");
  bubble.className = "bubble";
  // Render minimal bold markdown (**text**) safely
  const safe = escapeHtml(text).replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>");
  bubble.innerHTML = safe;

  row.appendChild(avatar);
  row.appendChild(bubble);
  el.chatMessages.appendChild(row);
  el.chatMessages.scrollTop = el.chatMessages.scrollHeight;
}

function setTyping(visible) {
  el.typingIndicator.classList.toggle("hidden", !visible);
  el.sendBtn.disabled = visible;
  el.userInput.disabled = visible;
}

function renderSuggestions(suggestions) {
  el.suggestionsBar.innerHTML = "";
  (suggestions || []).forEach((label) => {
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = "suggestion-chip";
    btn.textContent = label;
    btn.addEventListener("click", () => {
      if (label === "Restart Assessment") {
        restartConversation();
        return;
      }
      sendUserMessage(label);
    });
    el.suggestionsBar.appendChild(btn);
  });
}

function renderProgress(progress) {
  if (!progress) return;
  el.progressPhase.textContent = progress.phase;
  el.progressLabel.textContent = progress.label;
  el.progressFill.style.width = `${progress.percentage}%`;
}

function renderRecordedAnswers(answers) {
  el.recordedAnswersList.innerHTML = "";
  if (!answers || answers.length === 0) {
    el.answersEmptyHint.classList.remove("hidden");
    return;
  }
  el.answersEmptyHint.classList.add("hidden");

  answers.forEach((item) => {
    const li = document.createElement("li");
    li.className = "answer-item";

    const info = document.createElement("div");
    info.className = "answer-info";
    info.innerHTML = `<span class="answer-label">${escapeHtml(item.label)}</span><span class="answer-val">${escapeHtml(item.value)}</span>`;

    const editBtn = document.createElement("button");
    editBtn.type = "button";
    editBtn.className = "btn-edit";
    editBtn.textContent = "Edit";
    editBtn.addEventListener("click", () => openEditModal(item));

    li.appendChild(info);
    li.appendChild(editBtn);
    el.recordedAnswersList.appendChild(li);
  });
}

function renderCourseRecommendations(data) {
  if (!data || !data.top_courses) {
    el.courseResultsSection.classList.add("hidden");
    return;
  }

  el.courseResultsSection.classList.remove("hidden");
  const p = data.profile_analysis;
  el.profileSummaryBox.innerHTML = `
    <strong>Analyzed Profile:</strong>
    Subjects: ${escapeHtml(p.preferred_subjects.join(", "))} &bull;
    Strengths: ${escapeHtml(p.technical_strengths.join(", "))} &bull;
    Learning: ${escapeHtml(p.learning_preference)}
  `;

  el.courseCardsContainer.innerHTML = "";
  data.top_courses.forEach((course, index) => {
    const card = document.createElement("article");
    card.className = "rec-card";
    const tags = (course.matched_interests_and_skills || [])
      .map((t) => `<span class="tag">${escapeHtml(t)}</span>`)
      .join("");

    card.innerHTML = `
      <div class="rec-card-top">
        <div class="rank-title">
          <span class="rank-badge">#${index + 1}</span>
          <h3>${escapeHtml(course.course_name)}</h3>
        </div>
        <span class="compat-pill">${course.compatibility_percentage}% Match</span>
      </div>
      <div class="compat-bar">
        <div class="compat-fill" style="width: ${course.compatibility_percentage}%"></div>
      </div>
      <p class="rec-reason">${escapeHtml(course.why_it_suits)}</p>
      <div class="tag-row">${tags}</div>
      <div class="career-list">
        <strong>Career Opportunities:</strong> ${escapeHtml((course.career_opportunities || []).join(" • "))}
      </div>
    `;
    el.courseCardsContainer.appendChild(card);
  });
}

function renderCollegeRecommendations(data) {
  if (!data) {
    el.collegeResultsSection.classList.add("hidden");
    return;
  }

  el.collegeResultsSection.classList.remove("hidden");
  el.collegeCardsContainer.innerHTML = "";

  if (data.matched_count === 0) {
    el.collegeMetaNotice.innerHTML = `
      <strong>No Matching Top 10 Colleges Found</strong><br />
      ${escapeHtml(data.no_match_explanation)}
    `;
    return;
  }

  el.collegeMetaNotice.innerHTML = `
    Evaluated strictly against the <strong>Top 10 selected Tamil Nadu colleges</strong> for
    <strong>${escapeHtml(data.preferred_courses.join(", "))}</strong> at cutoff
    <strong>${escapeHtml(data.student_cutoff)}/200</strong> (${escapeHtml(data.budget_label)}).<br />
    <em>${escapeHtml(data.disclaimer)}</em>
  `;

  data.matches.forEach((col) => {
    const card = document.createElement("article");
    card.className = "rec-card";
    card.innerHTML = `
      <div class="rec-card-top">
        <div class="rank-title">
          <span class="rank-badge">#${col.rank}</span>
          <div>
            <h3>${escapeHtml(col.college_name)}</h3>
            <span style="font-size: 0.78rem; color: #475569;">${escapeHtml(col.location)} &bull; TNEA Code ${escapeHtml(col.tnea_code)}</span>
          </div>
        </div>
        <span class="tier-badge tier-${escapeHtml(col.estimated_competitiveness)}">${escapeHtml(col.estimated_competitiveness)}</span>
      </div>

      <div class="college-meta-grid">
        <div>
          <span class="meta-label">Suitable Branch</span>
          <span class="meta-value">${escapeHtml(col.suitable_branch)}</span>
        </div>
        <div>
          <span class="meta-label">Previous-Year OC Cutoff (${escapeHtml(col.academic_year)})</span>
          <span class="meta-value">${escapeHtml(col.previous_year_cutoff)} / 200</span>
        </div>
        <div>
          <span class="meta-label">Your TNEA Cutoff</span>
          <span class="meta-value">${escapeHtml(col.student_cutoff)} / 200</span>
        </div>
        <div>
          <span class="meta-label">Verified Tuition Fee</span>
          <span class="meta-value">${escapeHtml(col.fee_info)}</span>
        </div>
      </div>

      <p class="rec-reason">${escapeHtml(col.why_recommended)}</p>

      <div>
        <a class="college-link" href="${escapeHtml(col.website)}" target="_blank" rel="noopener noreferrer">
          Visit Official College Website &rarr;
        </a>
      </div>
    `;
    el.collegeCardsContainer.appendChild(card);
  });
}

function applyPayload(payload, showMessages = true) {
  state.sessionId = payload.session_id;
  renderProgress(payload.progress);
  renderSuggestions(payload.suggestions);
  renderRecordedAnswers(payload.recorded_answers);
  renderCourseRecommendations(payload.course_recommendations);
  renderCollegeRecommendations(payload.college_recommendations);

  el.userInput.placeholder = payload.placeholder || "Type your answer...";
  el.userInput.type = payload.input_type === "number" ? "text" : "text";

  if (showMessages && Array.isArray(payload.bot_messages)) {
    payload.bot_messages.forEach((msg) => {
      appendBubble("bot", msg, Boolean(payload.validation_error));
    });
  }
}

async function startConversation() {
  el.chatMessages.innerHTML = "";
  setTyping(true);
  try {
    const res = await fetch("/api/chat/start", { method: "POST" });
    const data = await res.json();
    setTyping(false);
    applyPayload(data, true);
  } catch (err) {
    setTyping(false);
    appendBubble("bot", "Unable to connect to CareerCompass server. Please refresh.", true);
  }
}

async function restartConversation() {
  el.chatMessages.innerHTML = "";
  setTyping(true);
  try {
    const res = await fetch("/api/chat/restart", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ session_id: state.sessionId }),
    });
    const data = await res.json();
    setTyping(false);
    applyPayload(data, true);
    el.userInput.focus();
  } catch (err) {
    setTyping(false);
    appendBubble("bot", "Could not restart session. Please refresh.", true);
  }
}

async function sendUserMessage(rawText) {
  const text = (rawText ?? el.userInput.value).trim();
  if (!text || state.isBusy) return;

  appendBubble("user", text);
  el.userInput.value = "";
  state.isBusy = true;
  setTyping(true);

  try {
    const res = await fetch("/api/chat/message", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ session_id: state.sessionId, message: text }),
    });
    const data = await res.json();
    // Slight natural pause so typing indicator is visibly smooth
    await new Promise((r) => setTimeout(r, 220));
    setTyping(false);
    state.isBusy = false;
    applyPayload(data, true);
    el.userInput.focus();
  } catch (err) {
    setTyping(false);
    state.isBusy = false;
    appendBubble("bot", "Something went wrong sending your response. Please try again.", true);
  }
}

function openEditModal(item) {
  state.editingStepId = item.step_id;
  el.editModalLabel.textContent = `Update "${item.label}" (current: ${item.value})`;
  el.editModalInput.value = item.value;
  el.editModalError.classList.add("hidden");
  el.editModal.classList.remove("hidden");
  el.editModalInput.focus();
}

function closeEditModal() {
  state.editingStepId = null;
  el.editModal.classList.add("hidden");
}

async function saveEditModal() {
  if (!state.editingStepId) return;
  const newVal = el.editModalInput.value.trim();
  if (!newVal) {
    el.editModalError.textContent = "Please enter a non-empty value.";
    el.editModalError.classList.remove("hidden");
    return;
  }

  try {
    const res = await fetch("/api/chat/edit", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        session_id: state.sessionId,
        step_id: state.editingStepId,
        new_value: newVal,
      }),
    });
    const data = await res.json();
    if (data.validation_error) {
      el.editModalError.textContent = data.validation_error;
      el.editModalError.classList.remove("hidden");
      return;
    }
    closeEditModal();
    applyPayload(data, true);
  } catch (err) {
    el.editModalError.textContent = "Failed to update answer. Please try again.";
    el.editModalError.classList.remove("hidden");
  }
}

el.chatForm.addEventListener("submit", (e) => {
  e.preventDefault();
  sendUserMessage();
});

el.restartBtn.addEventListener("click", restartConversation);
el.editCancelBtn.addEventListener("click", closeEditModal);
el.editSaveBtn.addEventListener("click", saveEditModal);
el.editModalInput.addEventListener("keydown", (e) => {
  if (e.key === "Enter") {
    e.preventDefault();
    saveEditModal();
  } else if (e.key === "Escape") {
    closeEditModal();
  }
});

startConversation();
