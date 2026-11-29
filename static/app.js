/* CareerPilot AI — Frontend SPA Controller */

const state = {
  user: null,
  currentRoute: "dashboard",
  careers: [],
  selectedGapCareerId: null,
  selectedRoadmapCareerId: null,
  aiProvider: "rule_based",
};

const ROUTE_META = {
  dashboard: { title: "Dashboard", subtitle: "Your personalized career command center" },
  discovery: { title: "Career Discovery", subtitle: "Discover paths aligned with your interests & strengths" },
  profile: { title: "Student Profile", subtitle: "Manage your academic background and career goals" },
  matches: { title: "Career Matches", subtitle: "Explore careers, required skills, education, and opportunities" },
  assessment: { title: "Skill Assessment", subtitle: "Rate your current proficiency from 0 to 5" },
  "gap-analysis": { title: "Skill Gap Analysis", subtitle: "Compare your current skills against target requirements" },
  roadmap: { title: "Learning Roadmap", subtitle: "Structured Beginner → Intermediate → Advanced path" },
  progress: { title: "Progress Tracking", subtitle: "Track milestones, skill readiness, and recent activity" },
};

const LEVEL_LABELS = {
  0: "0 · None",
  1: "1 · Beginner",
  2: "2 · Elementary",
  3: "3 · Intermediate",
  4: "4 · Advanced",
  5: "5 · Expert",
};

const DISCOVERY_OPTIONS = {
  interests: [
    "Artificial Intelligence & ML",
    "Software & Web Apps",
    "Data & Analytics",
    "Cybersecurity & Defense",
    "Embedded Systems & IoT",
    "Electronics & Hardware",
    "UI/UX & Product Design",
    "Cloud & DevOps",
  ],
  subjects: [
    "Programming & Algorithms",
    "Mathematics & Statistics",
    "Digital Electronics",
    "Computer Networks",
    "Database Systems",
    "Physics & Circuits",
    "Human-Computer Interaction",
    "Operating Systems",
  ],
  technical_skills: [
    "Python",
    "C Programming",
    "Data Structures",
    "Web Development",
    "SQL & Databases",
    "Machine Learning",
    "Digital Electronics",
    "Networking & Security",
    "UI/UX Design",
    "Cloud & DevOps",
  ],
  working_styles: [
    "Collaborative & Hybrid",
    "Analytical & Problem-Solving",
    "Hands-On Hardware & Building",
    "Creative & User-Focused",
    "Research & Deep-Dive",
  ],
};

// ---------------------------------------------------------------------------
// Utilities
// ---------------------------------------------------------------------------

function escapeHtml(str) {
  return String(str ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

function showToast(message, type = "info") {
  const container = document.getElementById("toast-container");
  const toast = document.createElement("div");
  toast.className = `toast ${type}`;
  toast.textContent = message;
  container.appendChild(toast);
  setTimeout(() => {
    toast.remove();
  }, 3600);
}

async function apiFetch(url, options = {}) {
  const opts = {
    credentials: "same-origin",
    headers: { "Content-Type": "application/json", ...(options.headers || {}) },
    ...options,
  };
  const resp = await fetch(url, opts);
  let data = null;
  try {
    data = await resp.json();
  } catch {
    data = {};
  }
  if (!resp.ok) {
    if (resp.status === 401 && state.user) {
      state.user = null;
      showAuthScreen();
    }
    const msg =
      typeof data?.detail === "string"
        ? data.detail
        : Array.isArray(data?.detail)
          ? data.detail.map((d) => d.msg).join(" ")
          : `Request failed (${resp.status})`;
    throw new Error(msg);
  }
  return data;
}

function renderProgressRing(pct, size = 76, stroke = 8) {
  const radius = (size - stroke) / 2;
  const circ = 2 * Math.PI * radius;
  const clamped = Math.max(0, Math.min(100, pct));
  const offset = circ - (clamped / 100) * circ;
  return `
    <svg width="${size}" height="${size}" viewBox="0 0 ${size} ${size}" aria-label="${clamped}%">
      <circle cx="${size / 2}" cy="${size / 2}" r="${radius}" fill="none" stroke="rgba(148,163,184,0.18)" stroke-width="${stroke}" />
      <circle cx="${size / 2}" cy="${size / 2}" r="${radius}" fill="none" stroke="url(#ringGrad)" stroke-width="${stroke}"
        stroke-linecap="round" stroke-dasharray="${circ}" stroke-dashoffset="${offset}"
        transform="rotate(-90 ${size / 2} ${size / 2})" />
      <defs>
        <linearGradient id="ringGrad" x1="0%" y1="0%" x2="100%" y2="100%">
          <stop offset="0%" stop-color="#38bdf8" />
          <stop offset="100%" stop-color="#a855f7" />
        </linearGradient>
      </defs>
      <text x="50%" y="50%" dominant-baseline="central" text-anchor="middle" fill="#f8fafc" font-size="14" font-weight="700">${clamped}%</text>
    </svg>
  `;
}

function priorityBadge(priority) {
  if (priority === "On Track") return `<span class="badge badge-success">On Track</span>`;
  if (priority === "Critical") return `<span class="badge badge-danger">Critical Gap</span>`;
  if (priority === "High") return `<span class="badge badge-warning">High Priority</span>`;
  return `<span class="badge badge-info">Moderate Gap</span>`;
}

function formatDateShort(iso) {
  if (!iso) return "";
  const d = new Date(iso);
  return isNaN(d.getTime()) ? iso : d.toLocaleDateString(undefined, { month: "short", day: "numeric", hour: "2-digit", minute: "2-digit" });
}

// ---------------------------------------------------------------------------
// Auth & Shell Lifecycle
// ---------------------------------------------------------------------------

function showAuthScreen() {
  document.getElementById("app-shell").classList.add("hidden");
  document.getElementById("auth-screen").classList.remove("hidden");
}

function showAppShell() {
  document.getElementById("auth-screen").classList.add("hidden");
  document.getElementById("app-shell").classList.remove("hidden");
  updateHeaderUser();
}

function updateHeaderUser() {
  if (!state.user) return;
  const name = state.user.full_name || "Student";
  document.getElementById("sidebar-user-name").textContent = name;
  document.getElementById("sidebar-user-email").textContent = state.user.email || "";
  document.getElementById("sidebar-avatar").textContent = name.charAt(0).toUpperCase();
  const targetTitle = state.user.target_career_title || "Not Set";
  document.getElementById("target-career-pill").textContent = `Target: ${targetTitle}`;
}

async function refreshHealthAndUser() {
  try {
    const health = await apiFetch("/api/health");
    state.aiProvider = health.ai_provider_configured;
    const pill = document.getElementById("ai-status-pill");
    pill.textContent =
      state.aiProvider === "rule_based"
        ? "Engine: Rule-Based (Local)"
        : `AI Engine: ${state.aiProvider.toUpperCase()}`;
  } catch {
    // Ignore
  }

  try {
    const me = await apiFetch("/api/auth/me");
    state.user = me.user;
    showAppShell();
    const hashRoute = location.hash.replace("#", "");
    const initialRoute = ROUTE_META[hashRoute] ? hashRoute : "dashboard";
    navigateTo(initialRoute);
  } catch {
    showAuthScreen();
  }
}

function closeMobileSidebar() {
  document.getElementById("sidebar").classList.remove("open");
  document.getElementById("sidebar-overlay").classList.add("hidden");
}

function navigateTo(route) {
  if (!ROUTE_META[route]) route = "dashboard";
  state.currentRoute = route;
  if (location.hash !== `#${route}`) {
    history.replaceState(null, "", `#${route}`);
  }

  document.querySelectorAll(".nav-item").forEach((btn) => {
    btn.classList.toggle("active", btn.dataset.route === route);
  });

  document.getElementById("page-title").textContent = ROUTE_META[route].title;
  document.getElementById("page-subtitle").textContent = ROUTE_META[route].subtitle;
  closeMobileSidebar();

  const container = document.getElementById("view-container");
  container.innerHTML = `<div class="loading-state">Loading ${escapeHtml(ROUTE_META[route].title)}...</div>`;

  const handlers = {
    dashboard: renderDashboardView,
    discovery: renderDiscoveryView,
    profile: renderProfileView,
    matches: renderMatchesView,
    assessment: renderAssessmentView,
    "gap-analysis": renderGapAnalysisView,
    roadmap: renderRoadmapView,
    progress: renderProgressView,
  };
  handlers[route]();
}

// ---------------------------------------------------------------------------
// 1. Dashboard View
// ---------------------------------------------------------------------------

async function renderDashboardView() {
  const container = document.getElementById("view-container");
  try {
    const data = await apiFetch("/api/dashboard");
    state.user = data.profile;
    updateHeaderUser();
    const m = data.metrics;

    const recsHtml = data.recommended_careers
      .map(
        (c) => `
        <div class="skill-row">
          <div>
            <div class="skill-name">${escapeHtml(c.title)}</div>
            <div class="skill-desc">${escapeHtml(c.category || "")}</div>
          </div>
          <div style="display:flex;align-items:center;gap:10px;">
            <span class="badge badge-purple">${c.match_score}% Match</span>
            <button class="btn btn-secondary btn-sm" data-nav="matches">Explore</button>
          </div>
        </div>`
      )
      .join("");

    const goalsHtml = data.upcoming_goals.length
      ? data.upcoming_goals
          .map(
            (g) => `
          <div class="skill-row">
            <div>
              <div class="skill-name">${escapeHtml(g.title)}</div>
              <div class="skill-desc">${escapeHtml(g.stage)} · ${escapeHtml(g.target_skill)} · ~${g.estimated_hours}h</div>
            </div>
            <span class="badge badge-info">${escapeHtml(g.type)}</span>
          </div>`
          )
          .join("")
      : `<p class="subtitle">No roadmap generated yet. Visit <strong>Learning Roadmap</strong> to build your personalized plan.</p>`;

    const gapsHtml = data.skill_gaps_preview
      .map(
        (g) => `
        <div class="stack-sm">
          <div style="display:flex;justify-content:space-between;font-size:0.86rem;">
            <span><strong>${escapeHtml(g.skill_name)}</strong> (${g.current_level}/${g.required_level})</span>
            <span>${priorityBadge(g.priority)}</span>
          </div>
          <div class="progress-track">
            <div class="progress-fill ${g.gap === 0 ? "green" : ""}" style="width:${g.readiness_pct}%"></div>
          </div>
        </div>`
      )
      .join("");

    const activityHtml = data.recent_activity.length
      ? data.recent_activity
          .map(
            (a) => `
          <div style="display:flex;justify-content:space-between;gap:12px;font-size:0.85rem;padding:8px 0;border-bottom:1px solid var(--border);">
            <span>${escapeHtml(a.description)}</span>
            <span style="color:var(--text-muted);white-space:nowrap;">${formatDateShort(a.created_at)}</span>
          </div>`
          )
          .join("")
      : `<p class="subtitle">No recent activity yet.</p>`;

    container.innerHTML = `
      <div class="stack-lg">
        <div class="hero-banner">
          <div>
            <h3>Welcome back, ${escapeHtml(data.profile.full_name)}!</h3>
            <p>${escapeHtml(data.profile.degree || "Student")} ${data.profile.branch_major ? "· " + escapeHtml(data.profile.branch_major) : ""} ${data.profile.year_of_study ? "· " + escapeHtml(data.profile.year_of_study) : ""}</p>
            <p style="margin-top:6px;">Target Career: <strong>${escapeHtml(data.target_career.title)}</strong> — ${escapeHtml(data.profile.career_goal || "Complete Career Discovery & Skill Assessment to refine your path.")}</p>
          </div>
          <div style="display:flex;gap:10px;flex-wrap:wrap;">
            <button class="btn btn-primary" data-nav="discovery">Run Career Discovery</button>
            <button class="btn btn-secondary" data-nav="roadmap">Open Roadmap</button>
          </div>
        </div>

        <div class="grid-3">
          <div class="card kpi-card">
            <div>
              <div class="kpi-label">Career Readiness Score</div>
              <div class="kpi-value">${m.career_readiness_score}%</div>
              <div class="kpi-sub">For ${escapeHtml(data.target_career.title)}</div>
            </div>
            ${renderProgressRing(m.career_readiness_score)}
          </div>

          <div class="card kpi-card">
            <div>
              <div class="kpi-label">Skills Completed</div>
              <div class="kpi-value">${m.skills_completed} / ${m.total_required_skills}</div>
              <div class="kpi-sub">Meeting target career level</div>
            </div>
            ${renderProgressRing(m.total_required_skills ? Math.round((m.skills_completed / m.total_required_skills) * 100) : 0)}
          </div>

          <div class="card kpi-card">
            <div>
              <div class="kpi-label">Learning Progress</div>
              <div class="kpi-value">${m.learning_progress_pct}%</div>
              <div class="kpi-sub">${m.roadmap_completed_items} of ${m.roadmap_total_items} milestones</div>
            </div>
            ${renderProgressRing(m.learning_progress_pct)}
          </div>
        </div>

        <div class="grid-2">
          <div class="card">
            <div class="card-header">
              <h4 class="card-title">Recommended Careers</h4>
              <button class="btn btn-ghost btn-sm" data-nav="matches">View All</button>
            </div>
            <div class="stack-sm">${recsHtml}</div>
          </div>

          <div class="card">
            <div class="card-header">
              <h4 class="card-title">Upcoming Learning Goals</h4>
              <button class="btn btn-ghost btn-sm" data-nav="roadmap">Go to Roadmap</button>
            </div>
            <div class="stack-sm">${goalsHtml}</div>
          </div>
        </div>

        <div class="grid-2">
          <div class="card">
            <div class="card-header">
              <h4 class="card-title">Skill Readiness Snapshot</h4>
              <button class="btn btn-ghost btn-sm" data-nav="gap-analysis">Full Gap Analysis</button>
            </div>
            <div class="stack-md">${gapsHtml}</div>
          </div>

          <div class="card">
            <div class="card-header">
              <h4 class="card-title">Recent Activity</h4>
              <button class="btn btn-ghost btn-sm" data-nav="progress">All Progress</button>
            </div>
            <div>${activityHtml}</div>
          </div>
        </div>
      </div>
    `;

    container.querySelectorAll("[data-nav]").forEach((btn) => {
      btn.addEventListener("click", () => navigateTo(btn.dataset.nav));
    });
  } catch (err) {
    container.innerHTML = `<div class="form-error">Failed to load dashboard: ${escapeHtml(err.message)}</div>`;
  }
}

// ---------------------------------------------------------------------------
// 2. Career Discovery View
// ---------------------------------------------------------------------------

async function renderDiscoveryView() {
  const container = document.getElementById("view-container");
  try {
    const existing = await apiFetch("/api/discovery");
    const prev = existing.discovery;

    const selected = {
      interests: new Set(prev?.interests || ["Artificial Intelligence & ML", "Software & Web Apps"]),
      subjects: new Set(prev?.favourite_subjects || ["Programming & Algorithms", "Mathematics & Statistics"]),
      tech: new Set(prev?.technical_skills || ["Python", "Data Structures"]),
    };

    const renderChips = (items, setObj, groupName) =>
      items
        .map(
          (item) =>
            `<button type="button" class="chip ${setObj.has(item) ? "selected" : ""}" data-group="${groupName}" data-value="${escapeHtml(item)}">${escapeHtml(item)}</button>`
        )
        .join("");

    const workOptions = DISCOVERY_OPTIONS.working_styles
      .map(
        (w) =>
          `<option value="${escapeHtml(w)}" ${prev?.working_style === w ? "selected" : ""}>${escapeHtml(w)}</option>`
      )
      .join("");

    container.innerHTML = `
      <div class="stack-lg">
        <div class="card">
          <div class="card-header">
            <div>
              <h3 class="card-title">Career Discovery Questionnaire</h3>
              <p class="subtitle">Select your interests, favourite subjects, skills, working style, and career aspirations.</p>
            </div>
          </div>

          <form id="discovery-form" class="stack-md" novalidate>
            <div class="form-group">
              <label>1. Areas of Interest (select 1 or more)</label>
              <div class="chip-group" id="chips-interests">${renderChips(DISCOVERY_OPTIONS.interests, selected.interests, "interests")}</div>
            </div>

            <div class="form-group">
              <label>2. Favourite Subjects (select 1 or more)</label>
              <div class="chip-group" id="chips-subjects">${renderChips(DISCOVERY_OPTIONS.subjects, selected.subjects, "subjects")}</div>
            </div>

            <div class="form-group">
              <label>3. Current Technical Skills</label>
              <div class="chip-group" id="chips-tech">${renderChips(DISCOVERY_OPTIONS.technical_skills, selected.tech, "tech")}</div>
            </div>

            <div class="grid-2">
              <div class="form-group">
                <label for="disc-work-style">4. Preferred Working Style</label>
                <select id="disc-work-style">${workOptions}</select>
              </div>
              <div class="form-group">
                <label for="disc-aspirations">5. Career Aspirations</label>
                <textarea id="disc-aspirations" placeholder="Describe the kind of problems you want to solve or roles you dream of...">${escapeHtml(prev?.aspirations || "I want to build intelligent software and AI products that solve real-world problems.")}</textarea>
              </div>
            </div>

            <div id="discovery-error" class="form-error hidden"></div>
            <div>
              <button type="submit" id="discovery-submit" class="btn btn-primary">Analyze & Recommend Careers</button>
            </div>
          </form>
        </div>

        <div id="discovery-results"></div>
      </div>
    `;

    const renderResults = (analysis) => {
      const resultsEl = document.getElementById("discovery-results");
      if (!analysis) {
        resultsEl.innerHTML = "";
        return;
      }
      const cards = (analysis.recommendations || [])
        .map(
          (r) => `
          <div class="card career-card">
            <div style="display:flex;justify-content:space-between;align-items:flex-start;gap:10px;">
              <div>
                <span class="badge badge-info">${escapeHtml(r.category || "")}</span>
                <h4 style="margin-top:8px;font-size:1.1rem;">${escapeHtml(r.title)}</h4>
              </div>
              <span class="badge badge-purple" style="font-size:0.88rem;">${r.match_score}% Match</span>
            </div>
            <p style="font-size:0.88rem;color:var(--text-secondary);">${escapeHtml(r.match_reason)}</p>
            <div style="font-size:0.82rem;">
              <strong>Strengths:</strong> ${escapeHtml((r.strengths || []).join(", "))}
            </div>
            <div style="font-size:0.82rem;color:var(--amber-400);">
              <strong>Growth Areas:</strong> ${escapeHtml((r.growth_areas || []).join(", "))}
            </div>
            <div style="display:flex;gap:8px;margin-top:auto;flex-wrap:wrap;">
              <button class="btn btn-primary btn-sm select-target-btn" data-career-id="${r.career_id}">Set Target Career</button>
              <button class="btn btn-secondary btn-sm gap-btn" data-career-id="${r.career_id}">View Skill Gaps</button>
            </div>
          </div>`
        )
        .join("");

      resultsEl.innerHTML = `
        <div class="stack-md">
          <div class="ai-notice">
            <span><strong>${escapeHtml(analysis.ai_notice || "Analysis Complete")}</strong></span>
            <span class="badge ${analysis.ai_source === "rule_based" ? "badge-warning" : "badge-success"}">${escapeHtml(analysis.ai_source)}</span>
          </div>
          <div class="card">
            <h4 class="card-title" style="margin-bottom:8px;">Personalized Career Summary</h4>
            <p style="color:var(--text-secondary);">${escapeHtml(analysis.summary)}</p>
          </div>
          <div class="grid-2">${cards}</div>
        </div>
      `;

      resultsEl.querySelectorAll(".select-target-btn").forEach((btn) => {
        btn.addEventListener("click", async () => {
          try {
            const res = await apiFetch(`/api/careers/${btn.dataset.careerId}/select`, { method: "POST" });
            state.user.target_career_id = res.target_career_id;
            state.user.target_career_title = res.target_career_title;
            updateHeaderUser();
            showToast(`Target career set to ${res.target_career_title}`, "success");
          } catch (e) {
            showToast(e.message, "error");
          }
        });
      });

      resultsEl.querySelectorAll(".gap-btn").forEach((btn) => {
        btn.addEventListener("click", () => {
          state.selectedGapCareerId = Number(btn.dataset.careerId);
          navigateTo("gap-analysis");
        });
      });
    };

    if (prev?.ai_analysis) {
      renderResults(prev.ai_analysis);
    }

    container.querySelectorAll(".chip").forEach((chip) => {
      chip.addEventListener("click", () => {
        const grp = chip.dataset.group;
        const val = chip.dataset.value;
        if (selected[grp].has(val)) {
          selected[grp].delete(val);
          chip.classList.remove("selected");
        } else {
          selected[grp].add(val);
          chip.classList.add("selected");
        }
      });
    });

    document.getElementById("discovery-form").addEventListener("submit", async (e) => {
      e.preventDefault();
      const errEl = document.getElementById("discovery-error");
      errEl.classList.add("hidden");

      const aspirations = document.getElementById("disc-aspirations").value.trim();
      const workingStyle = document.getElementById("disc-work-style").value;

      if (selected.interests.size === 0 || selected.subjects.size === 0) {
        errEl.textContent = "Please select at least one interest and one favourite subject.";
        errEl.classList.remove("hidden");
        return;
      }
      if (aspirations.length < 5) {
        errEl.textContent = "Please describe your career aspirations (at least 5 characters).";
        errEl.classList.remove("hidden");
        return;
      }

      const submitBtn = document.getElementById("discovery-submit");
      submitBtn.disabled = true;
      submitBtn.textContent = "Analyzing Profile...";

      try {
        const res = await apiFetch("/api/discovery/analyze", {
          method: "POST",
          body: JSON.stringify({
            interests: Array.from(selected.interests),
            favourite_subjects: Array.from(selected.subjects),
            technical_skills: Array.from(selected.tech),
            working_style: workingStyle,
            aspirations,
          }),
        });
        renderResults(res.analysis);
        showToast("Career discovery analysis updated!", "success");
      } catch (err) {
        errEl.textContent = err.message;
        errEl.classList.remove("hidden");
      } finally {
        submitBtn.disabled = false;
        submitBtn.textContent = "Analyze & Recommend Careers";
      }
    });
  } catch (err) {
    container.innerHTML = `<div class="form-error">Failed to load Career Discovery: ${escapeHtml(err.message)}</div>`;
  }
}

// ---------------------------------------------------------------------------
// 3. Student Profile View
// ---------------------------------------------------------------------------

async function renderProfileView() {
  const container = document.getElementById("view-container");
  try {
    const [profData, careersData] = await Promise.all([apiFetch("/api/profile"), apiFetch("/api/careers")]);
    const p = profData.profile;
    const careerOpts = careersData.careers
      .map(
        (c) => `<option value="${c.id}" ${p.target_career_id === c.id ? "selected" : ""}>${escapeHtml(c.title)}</option>`
      )
      .join("");

    const workOpts = DISCOVERY_OPTIONS.working_styles
      .map(
        (w) => `<option value="${escapeHtml(w)}" ${p.preferred_work_style === w ? "selected" : ""}>${escapeHtml(w)}</option>`
      )
      .join("");

    container.innerHTML = `
      <div class="card" style="max-width:860px;">
        <div class="card-header">
          <div>
            <h3 class="card-title">Student Academic & Career Profile</h3>
            <p class="subtitle">Your profile personalizes AI recommendations, gap analysis, and roadmaps.</p>
          </div>
        </div>

        <form id="profile-form" class="stack-md" novalidate>
          <div class="grid-2">
            <div class="form-group">
              <label for="prof-name">Full Name *</label>
              <input id="prof-name" type="text" value="${escapeHtml(p.full_name)}" required minlength="2" />
            </div>
            <div class="form-group">
              <label for="prof-email">Email (Read-Only)</label>
              <input id="prof-email" type="email" value="${escapeHtml(p.email)}" disabled />
            </div>
            <div class="form-group">
              <label for="prof-degree">Degree Program</label>
              <input id="prof-degree" type="text" placeholder="e.g., B.Tech, B.S., M.Sc" value="${escapeHtml(p.degree)}" />
            </div>
            <div class="form-group">
              <label for="prof-branch">Branch / Major</label>
              <input id="prof-branch" type="text" placeholder="e.g., Computer Science, ECE" value="${escapeHtml(p.branch_major)}" />
            </div>
            <div class="form-group">
              <label for="prof-year">Year of Study</label>
              <input id="prof-year" type="text" placeholder="e.g., 2nd Year, Final Year" value="${escapeHtml(p.year_of_study)}" />
            </div>
            <div class="form-group">
              <label for="prof-uni">University / College</label>
              <input id="prof-uni" type="text" placeholder="Your institution" value="${escapeHtml(p.university)}" />
            </div>
            <div class="form-group">
              <label for="prof-work">Preferred Working Style</label>
              <select id="prof-work">${workOpts}</select>
            </div>
            <div class="form-group">
              <label for="prof-target">Target Career</label>
              <select id="prof-target">
                <option value="">-- Select Target Career --</option>
                ${careerOpts}
              </select>
            </div>
          </div>

          <div class="form-group">
            <label for="prof-goal">Career Goal Statement</label>
            <input id="prof-goal" type="text" placeholder="What role or impact are you aiming for?" value="${escapeHtml(p.career_goal)}" />
          </div>

          <div class="form-group">
            <label for="prof-bio">Short Bio & Academic Interests</label>
            <textarea id="prof-bio" placeholder="Tell us about your projects, hackathons, or coursework...">${escapeHtml(p.bio)}</textarea>
          </div>

          <div id="profile-error" class="form-error hidden"></div>
          <div style="display:flex;gap:12px;">
            <button type="submit" id="profile-save-btn" class="btn btn-primary">Save Profile</button>
            <button type="button" class="btn btn-secondary" id="goto-discovery-btn">Next: Career Discovery</button>
          </div>
        </form>
      </div>
    `;

    document.getElementById("goto-discovery-btn").addEventListener("click", () => navigateTo("discovery"));

    document.getElementById("profile-form").addEventListener("submit", async (e) => {
      e.preventDefault();
      const errEl = document.getElementById("profile-error");
      errEl.classList.add("hidden");

      const fullName = document.getElementById("prof-name").value.trim();
      if (fullName.length < 2) {
        errEl.textContent = "Full Name must be at least 2 characters.";
        errEl.classList.remove("hidden");
        return;
      }

      const saveBtn = document.getElementById("profile-save-btn");
      saveBtn.disabled = true;
      saveBtn.textContent = "Saving...";

      const targetVal = document.getElementById("prof-target").value;

      try {
        const res = await apiFetch("/api/profile", {
          method: "PUT",
          body: JSON.stringify({
            full_name: fullName,
            degree: document.getElementById("prof-degree").value,
            branch_major: document.getElementById("prof-branch").value,
            year_of_study: document.getElementById("prof-year").value,
            university: document.getElementById("prof-uni").value,
            preferred_work_style: document.getElementById("prof-work").value,
            target_career_id: targetVal ? Number(targetVal) : null,
            career_goal: document.getElementById("prof-goal").value,
            bio: document.getElementById("prof-bio").value,
          }),
        });
        state.user = res.profile;
        updateHeaderUser();
        showToast("Student profile saved!", "success");
      } catch (err) {
        errEl.textContent = err.message;
        errEl.classList.remove("hidden");
      } finally {
        saveBtn.disabled = false;
        saveBtn.textContent = "Save Profile";
      }
    });
  } catch (err) {
    container.innerHTML = `<div class="form-error">Failed to load profile: ${escapeHtml(err.message)}</div>`;
  }
}

// ---------------------------------------------------------------------------
// 4. Career Matches View
// ---------------------------------------------------------------------------

async function renderMatchesView() {
  const container = document.getElementById("view-container");
  try {
    const data = await apiFetch("/api/careers");
    state.careers = data.careers;

    container.innerHTML = `
      <div class="stack-lg">
        <div class="card" style="display:flex;gap:14px;align-items:center;flex-wrap:wrap;justify-content:space-between;">
          <input id="career-search" type="text" placeholder="Search careers or skills (e.g., AI, Embedded, Python)..." style="max-width:380px;" />
          <div style="display:flex;gap:8px;align-items:center;">
            <span class="subtitle">${data.careers.length} Career Paths Available</span>
          </div>
        </div>
        <div id="careers-grid" class="grid-2"></div>
      </div>
    `;

    const drawGrid = (filterText = "") => {
      const q = filterText.trim().toLowerCase();
      const filtered = state.careers.filter((c) => {
        if (!q) return true;
        const skillNames = c.required_skills.map((s) => s.skill_name.toLowerCase()).join(" ");
        return (
          c.title.toLowerCase().includes(q) ||
          c.category.toLowerCase().includes(q) ||
          c.description.toLowerCase().includes(q) ||
          skillNames.includes(q)
        );
      });

      const grid = document.getElementById("careers-grid");
      if (!filtered.length) {
        grid.innerHTML = `<div class="card">No careers matched your search.</div>`;
        return;
      }

      grid.innerHTML = filtered
        .map(
          (c) => `
          <div class="card career-card ${c.is_target ? "target" : ""}">
            <div style="display:flex;justify-content:space-between;align-items:flex-start;gap:10px;">
              <div>
                <span class="badge badge-info">${escapeHtml(c.category)}</span>
                ${c.is_target ? `<span class="badge badge-purple" style="margin-left:6px;">Target Career</span>` : ""}
                <h3 style="margin-top:8px;font-size:1.18rem;">${escapeHtml(c.title)}</h3>
              </div>
              <div style="text-align:right;">
                <span class="badge badge-purple">${c.match_score}% Match</span>
                <div style="font-size:0.75rem;color:var(--text-muted);margin-top:4px;">Readiness: ${c.readiness_score}%</div>
              </div>
            </div>

            <p style="font-size:0.88rem;color:var(--text-secondary);">${escapeHtml(c.description)}</p>

            <div>
              <div style="font-size:0.8rem;font-weight:700;color:var(--text-muted);margin-bottom:6px;">REQUIRED SKILLS (0–5)</div>
              <div class="chip-group">
                ${c.required_skills
                  .map(
                    (s) =>
                      `<span class="badge badge-info">${escapeHtml(s.skill_name)} · Lvl ${s.required_level}</span>`
                  )
                  .join("")}
              </div>
            </div>

            <div class="grid-2" style="gap:12px;">
              <div>
                <div style="font-size:0.78rem;font-weight:700;color:var(--text-muted);margin-bottom:4px;">EDUCATION SUGGESTIONS</div>
                <ul class="career-meta-list">
                  ${c.education_suggestions.map((ed) => `<li>${escapeHtml(ed)}</li>`).join("")}
                </ul>
              </div>
              <div>
                <div style="font-size:0.78rem;font-weight:700;color:var(--text-muted);margin-bottom:4px;">CAREER OPPORTUNITIES</div>
                <ul class="career-meta-list">
                  ${c.career_opportunities.map((op) => `<li>${escapeHtml(op)}</li>`).join("")}
                </ul>
              </div>
            </div>

            <div style="display:flex;justify-content:space-between;font-size:0.8rem;color:var(--text-muted);border-top:1px solid var(--border);padding-top:10px;">
              <span>Est. Range: <strong style="color:var(--text-secondary);">${escapeHtml(c.avg_salary_range)}</strong></span>
              <span>Outlook: <strong style="color:var(--green-400);">${escapeHtml(c.growth_outlook)}</strong></span>
            </div>

            <div style="display:flex;gap:8px;flex-wrap:wrap;">
              <button class="btn ${c.is_target ? "btn-ghost" : "btn-primary"} btn-sm select-career-btn" data-id="${c.id}">
                ${c.is_target ? "Current Target" : "Select Target Career"}
              </button>
              <button class="btn btn-secondary btn-sm analyze-gap-btn" data-id="${c.id}">Skill Gap Analysis</button>
              <button class="btn btn-secondary btn-sm roadmap-btn" data-id="${c.id}">Build Roadmap</button>
            </div>
          </div>`
        )
        .join("");

      grid.querySelectorAll(".select-career-btn").forEach((btn) => {
        btn.addEventListener("click", async () => {
          try {
            const res = await apiFetch(`/api/careers/${btn.dataset.id}/select`, { method: "POST" });
            state.user.target_career_id = res.target_career_id;
            state.user.target_career_title = res.target_career_title;
            updateHeaderUser();
            showToast(`Selected ${res.target_career_title} as target career!`, "success");
            renderMatchesView();
          } catch (err) {
            showToast(err.message, "error");
          }
        });
      });

      grid.querySelectorAll(".analyze-gap-btn").forEach((btn) => {
        btn.addEventListener("click", () => {
          state.selectedGapCareerId = Number(btn.dataset.id);
          navigateTo("gap-analysis");
        });
      });

      grid.querySelectorAll(".roadmap-btn").forEach((btn) => {
        btn.addEventListener("click", () => {
          state.selectedRoadmapCareerId = Number(btn.dataset.id);
          navigateTo("roadmap");
        });
      });
    };

    drawGrid("");
    document.getElementById("career-search").addEventListener("input", (e) => drawGrid(e.target.value));
  } catch (err) {
    container.innerHTML = `<div class="form-error">Failed to load career matches: ${escapeHtml(err.message)}</div>`;
  }
}

// ---------------------------------------------------------------------------
// 5. Skill Assessment View
// ---------------------------------------------------------------------------

async function renderAssessmentView() {
  const container = document.getElementById("view-container");
  try {
    const data = await apiFetch("/api/skills");
    const ratings = {};
    data.skills.forEach((s) => {
      ratings[s.id] = s.current_level;
    });

    const rowsHtml = data.skills
      .map((s) => {
        const btns = [0, 1, 2, 3, 4, 5]
          .map(
            (lvl) =>
              `<button type="button" class="rate-btn ${s.current_level === lvl ? "active" : ""}" data-skill-id="${s.id}" data-level="${lvl}">${lvl}</button>`
          )
          .join("");
        return `
          <div class="skill-row">
            <div class="skill-info">
              <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;">
                <span class="skill-name">${escapeHtml(s.name)}</span>
                <span class="badge badge-info">${escapeHtml(s.category)}</span>
              </div>
              <div class="skill-desc">${escapeHtml(s.description)}</div>
            </div>
            <div class="rating-pills">
              ${btns}
              <span class="rating-label" id="rate-label-${s.id}">${LEVEL_LABELS[s.current_level]}</span>
            </div>
          </div>`;
      })
      .join("");

    container.innerHTML = `
      <div class="stack-lg">
        <div class="card">
          <div class="card-header" style="flex-wrap:wrap;">
            <div>
              <h3 class="card-title">Self-Assess Your Current Skills (0–5 Scale)</h3>
              <p class="subtitle">0 = No experience · 3 = Can build projects · 5 = Deep mastery</p>
            </div>
            <div style="display:flex;gap:10px;">
              <button id="save-skills-btn" class="btn btn-primary">Save Skill Assessment</button>
              <button id="goto-gaps-btn" class="btn btn-secondary">View Skill Gaps</button>
            </div>
          </div>

          <div class="stack-sm">${rowsHtml}</div>
        </div>
      </div>
    `;

    container.querySelectorAll(".rate-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        const skillId = Number(btn.dataset.skillId);
        const level = Number(btn.dataset.level);
        ratings[skillId] = level;

        container.querySelectorAll(`.rate-btn[data-skill-id="${skillId}"]`).forEach((b) => {
          b.classList.toggle("active", Number(b.dataset.level) === level);
        });
        document.getElementById(`rate-label-${skillId}`).textContent = LEVEL_LABELS[level];
      });
    });

    document.getElementById("save-skills-btn").addEventListener("click", async () => {
      const btn = document.getElementById("save-skills-btn");
      btn.disabled = true;
      btn.textContent = "Saving...";
      try {
        const payload = Object.entries(ratings).map(([skill_id, current_level]) => ({
          skill_id: Number(skill_id),
          current_level,
        }));
        await apiFetch("/api/skills/assess", {
          method: "PUT",
          body: JSON.stringify({ ratings: payload }),
        });
        showToast("Skill assessment saved to database!", "success");
      } catch (err) {
        showToast(err.message, "error");
      } finally {
        btn.disabled = false;
        btn.textContent = "Save Skill Assessment";
      }
    });

    document.getElementById("goto-gaps-btn").addEventListener("click", () => navigateTo("gap-analysis"));
  } catch (err) {
    container.innerHTML = `<div class="form-error">Failed to load skills: ${escapeHtml(err.message)}</div>`;
  }
}

// ---------------------------------------------------------------------------
// 6. Skill Gap Analysis View
// ---------------------------------------------------------------------------

async function renderGapAnalysisView() {
  const container = document.getElementById("view-container");
  try {
    const careersData = await apiFetch("/api/careers");
    const targetId = state.selectedGapCareerId || careersData.target_career_id || careersData.careers[0]?.id;
    const gapData = await apiFetch(`/api/skill-gap?career_id=${targetId}`);

    const careerOptions = careersData.careers
      .map(
        (c) => `<option value="${c.id}" ${c.id === gapData.career.id ? "selected" : ""}>${escapeHtml(c.title)}</option>`
      )
      .join("");

    const gapRows = gapData.gaps
      .map((g) => {
        const curPct = Math.round((g.current_level / 5) * 100);
        const reqPct = Math.round((g.required_level / 5) * 100);
        return `
          <div class="card" style="padding:16px;">
            <div style="display:flex;justify-content:space-between;align-items:center;gap:10px;flex-wrap:wrap;margin-bottom:10px;">
              <div>
                <strong>${escapeHtml(g.skill_name)}</strong>
                <span class="subtitle" style="margin-left:8px;">${escapeHtml(g.skill_category)}</span>
              </div>
              <div style="display:flex;align-items:center;gap:10px;">
                <span style="font-size:0.84rem;color:var(--text-secondary);">Gap: <strong>${g.gap === 0 ? "0 (Met)" : "-" + g.gap + " lvl"}</strong></span>
                ${priorityBadge(g.priority)}
              </div>
            </div>

            <div class="stack-sm">
              <div style="display:flex;align-items:center;gap:12px;">
                <span style="width:110px;font-size:0.8rem;color:var(--text-muted);">Current (${g.current_level}/5)</span>
                <div class="progress-track"><div class="progress-fill cyan" style="width:${curPct}%"></div></div>
              </div>
              <div style="display:flex;align-items:center;gap:12px;">
                <span style="width:110px;font-size:0.8rem;color:var(--text-muted);">Required (${g.required_level}/5)</span>
                <div class="progress-track"><div class="progress-fill" style="width:${reqPct}%"></div></div>
              </div>
            </div>
          </div>`;
      })
      .join("");

    container.innerHTML = `
      <div class="stack-lg">
        <div class="card" style="display:flex;justify-content:space-between;align-items:center;gap:16px;flex-wrap:wrap;">
          <div style="display:flex;align-items:center;gap:16px;">
            ${renderProgressRing(gapData.readiness_score)}
            <div>
              <div class="kpi-label">Readiness for ${escapeHtml(gapData.career.title)}</div>
              <div style="font-size:1.25rem;font-weight:700;">${gapData.skills_met} of ${gapData.total_required_skills} Required Skills Met</div>
              <div class="subtitle">Prioritize Critical and High Priority gaps below.</div>
            </div>
          </div>

          <div style="display:flex;gap:10px;align-items:center;flex-wrap:wrap;">
            <select id="gap-career-select" style="width:230px;">${careerOptions}</select>
            <button id="gap-build-roadmap" class="btn btn-primary">Generate Learning Roadmap</button>
          </div>
        </div>

        <div class="stack-md">${gapRows}</div>
      </div>
    `;

    document.getElementById("gap-career-select").addEventListener("change", (e) => {
      state.selectedGapCareerId = Number(e.target.value);
      renderGapAnalysisView();
    });

    document.getElementById("gap-build-roadmap").addEventListener("click", () => {
      state.selectedRoadmapCareerId = gapData.career.id;
      navigateTo("roadmap");
    });
  } catch (err) {
    container.innerHTML = `<div class="form-error">Failed to load skill gap analysis: ${escapeHtml(err.message)}</div>`;
  }
}

// ---------------------------------------------------------------------------
// 7. Learning Roadmap View
// ---------------------------------------------------------------------------

async function renderRoadmapView() {
  const container = document.getElementById("view-container");
  try {
    const careersData = await apiFetch("/api/careers");
    const targetId = state.selectedRoadmapCareerId || careersData.target_career_id || careersData.careers[0]?.id;
    const rmData = await apiFetch(`/api/roadmap?career_id=${targetId}`);

    const careerOptions = careersData.careers
      .map(
        (c) => `<option value="${c.id}" ${c.id === rmData.target_career.id ? "selected" : ""}>${escapeHtml(c.title)}</option>`
      )
      .join("");

    const roadmap = rmData.roadmap;

    const stagesHtml = roadmap
      ? roadmap.stages
          .map(
            (st) => `
          <div class="card stage-card ${escapeHtml(st.stage)}">
            <div class="card-header" style="flex-wrap:wrap;">
              <div>
                <h4 class="card-title">${escapeHtml(st.stage)} Stage</h4>
                <p class="subtitle">${escapeHtml(st.focus)}</p>
              </div>
              <span class="badge badge-purple">${escapeHtml(st.duration)}</span>
            </div>
            <div class="stack-sm">
              ${st.items
                .map(
                  (item) => `
                <label class="roadmap-item ${item.completed ? "done" : ""}">
                  <input type="checkbox" class="roadmap-check" data-roadmap-id="${roadmap.id}" data-item-id="${escapeHtml(item.id)}" ${item.completed ? "checked" : ""} />
                  <div style="flex:1;">
                    <div class="item-title">${escapeHtml(item.title)}</div>
                    <div class="item-desc">${escapeHtml(item.description)}</div>
                    <div class="item-meta">
                      <span class="badge badge-info">${escapeHtml(item.type)}</span>
                      <span class="badge badge-purple">${escapeHtml(item.target_skill)}</span>
                      <span class="badge badge-warning">~${item.estimated_hours} hrs</span>
                    </div>
                  </div>
                </label>`
                )
                .join("")}
            </div>
          </div>`
          )
          .join("")
      : `<div class="card" style="text-align:center;padding:36px;">
          <h3>No Learning Roadmap Generated Yet for ${escapeHtml(rmData.target_career.title)}</h3>
          <p class="subtitle" style="margin:8px 0 18px;">Click <strong>Generate Personalized Roadmap</strong> above to build a 3-stage plan tailored to your skill gaps.</p>
        </div>`;

    container.innerHTML = `
      <div class="stack-lg">
        <div class="card" style="display:flex;justify-content:space-between;align-items:center;gap:14px;flex-wrap:wrap;">
          <div>
            <h3 class="card-title">${roadmap ? escapeHtml(roadmap.title) : "Personalized Learning Roadmap"}</h3>
            <p class="subtitle">${roadmap ? escapeHtml(roadmap.summary) : "Tailored to your target career and current skill gaps."}</p>
          </div>
          <div style="display:flex;gap:10px;align-items:center;flex-wrap:wrap;">
            <select id="roadmap-career-select" style="width:220px;">${careerOptions}</select>
            <button id="generate-roadmap-btn" class="btn btn-primary">${roadmap ? "Regenerate Roadmap" : "Generate Personalized Roadmap"}</button>
          </div>
        </div>

        ${
          roadmap
            ? `<div class="card">
                <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px;flex-wrap:wrap;gap:8px;">
                  <span><strong>Roadmap Completion:</strong> ${roadmap.completed_items} / ${roadmap.total_items} milestones (${roadmap.completion_pct}%)</span>
                  <span class="badge ${roadmap.ai_source === "rule_based" ? "badge-warning" : "badge-success"}">Source: ${escapeHtml(roadmap.ai_source)}</span>
                </div>
                <div class="progress-track"><div class="progress-fill green" style="width:${roadmap.completion_pct}%"></div></div>
              </div>`
            : ""
        }

        <div class="stack-md">${stagesHtml}</div>
      </div>
    `;

    document.getElementById("roadmap-career-select").addEventListener("change", (e) => {
      state.selectedRoadmapCareerId = Number(e.target.value);
      renderRoadmapView();
    });

    document.getElementById("generate-roadmap-btn").addEventListener("click", async () => {
      const btn = document.getElementById("generate-roadmap-btn");
      btn.disabled = true;
      btn.textContent = "Generating...";
      try {
        await apiFetch("/api/roadmap/generate", {
          method: "POST",
          body: JSON.stringify({ career_id: Number(document.getElementById("roadmap-career-select").value) }),
        });
        showToast("Personalized learning roadmap generated!", "success");
        renderRoadmapView();
      } catch (err) {
        showToast(err.message, "error");
        btn.disabled = false;
        btn.textContent = "Generate Personalized Roadmap";
      }
    });

    container.querySelectorAll(".roadmap-check").forEach((chk) => {
      chk.addEventListener("change", async () => {
        const roadmapId = chk.dataset.roadmapId;
        const itemId = chk.dataset.itemId;
        try {
          await apiFetch(`/api/roadmap/${roadmapId}/items/${encodeURIComponent(itemId)}`, {
            method: "PATCH",
            body: JSON.stringify({ completed: chk.checked }),
          });
          showToast(chk.checked ? "Milestone completed!" : "Milestone reopened.", "success");
          renderRoadmapView();
        } catch (err) {
          chk.checked = !chk.checked;
          showToast(err.message, "error");
        }
      });
    });
  } catch (err) {
    container.innerHTML = `<div class="form-error">Failed to load roadmap: ${escapeHtml(err.message)}</div>`;
  }
}

// ---------------------------------------------------------------------------
// 8. Progress Tracking View
// ---------------------------------------------------------------------------

async function renderProgressView() {
  const container = document.getElementById("view-container");
  try {
    const data = await apiFetch("/api/progress");
    const rm = data.roadmap;

    const stageBars = data.stage_breakdown.length
      ? data.stage_breakdown
          .map(
            (st) => `
          <div class="stack-sm">
            <div style="display:flex;justify-content:space-between;font-size:0.88rem;">
              <span><strong>${escapeHtml(st.stage)}</strong> (${st.duration})</span>
              <span>${st.completed} / ${st.total} (${st.pct}%)</span>
            </div>
            <div class="progress-track"><div class="progress-fill ${st.pct === 100 ? "green" : ""}" style="width:${st.pct}%"></div></div>
          </div>`
          )
          .join("")
      : `<p class="subtitle">Generate a learning roadmap to track stage-by-stage progress.</p>`;

    const skillBars = data.skill_gaps
      .map(
        (g) => `
        <div class="stack-sm">
          <div style="display:flex;justify-content:space-between;font-size:0.85rem;">
            <span>${escapeHtml(g.skill_name)}</span>
            <span>${g.current_level} / ${g.required_level}</span>
          </div>
          <div class="progress-track"><div class="progress-fill cyan" style="width:${g.readiness_pct}%"></div></div>
        </div>`
      )
      .join("");

    const logsHtml = data.activity_logs.length
      ? data.activity_logs
          .map(
            (l) => `
          <div style="display:flex;justify-content:space-between;gap:12px;padding:10px 0;border-bottom:1px solid var(--border);font-size:0.86rem;">
            <div>
              <span class="badge badge-info" style="margin-right:8px;">${escapeHtml(l.action_type)}</span>
              <span>${escapeHtml(l.description)}</span>
            </div>
            <span style="color:var(--text-muted);white-space:nowrap;">${formatDateShort(l.created_at)}</span>
          </div>`
          )
          .join("")
      : `<p class="subtitle">No activity recorded yet.</p>`;

    container.innerHTML = `
      <div class="stack-lg">
        <div class="grid-2">
          <div class="card kpi-card">
            <div>
              <div class="kpi-label">Career Readiness (${escapeHtml(data.target_career.title)})</div>
              <div class="kpi-value">${data.readiness_score}%</div>
              <div class="kpi-sub">Based on your latest skill assessment</div>
            </div>
            ${renderProgressRing(data.readiness_score, 84, 9)}
          </div>

          <div class="card kpi-card">
            <div>
              <div class="kpi-label">Roadmap Milestones Completed</div>
              <div class="kpi-value">${rm ? rm.completed_items : 0} / ${rm ? rm.total_items : 0}</div>
              <div class="kpi-sub">${rm ? rm.completion_pct + "% overall roadmap completion" : "No roadmap created yet"}</div>
            </div>
            ${renderProgressRing(rm ? rm.completion_pct : 0, 84, 9)}
          </div>
        </div>

        <div class="grid-2">
          <div class="card">
            <h4 class="card-title" style="margin-bottom:14px;">Stage Completion Breakdown</h4>
            <div class="stack-md">${stageBars}</div>
          </div>

          <div class="card">
            <h4 class="card-title" style="margin-bottom:14px;">Skill Readiness Breakdown</h4>
            <div class="stack-md">${skillBars}</div>
          </div>
        </div>

        <div class="card">
          <h4 class="card-title" style="margin-bottom:10px;">Activity History</h4>
          <div>${logsHtml}</div>
        </div>
      </div>
    `;
  } catch (err) {
    container.innerHTML = `<div class="form-error">Failed to load progress tracking: ${escapeHtml(err.message)}</div>`;
  }
}

// ---------------------------------------------------------------------------
// Event Wiring
// ---------------------------------------------------------------------------

document.addEventListener("DOMContentLoaded", () => {
  // Auth tabs
  document.querySelectorAll("[data-auth-tab]").forEach((tab) => {
    tab.addEventListener("click", () => {
      const mode = tab.dataset.authTab;
      document.querySelectorAll("[data-auth-tab]").forEach((t) => t.classList.toggle("active", t === tab));
      document.getElementById("login-form").classList.toggle("hidden", mode !== "login");
      document.getElementById("register-form").classList.toggle("hidden", mode !== "register");
    });
  });

  // Login submit
  document.getElementById("login-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const errEl = document.getElementById("login-error");
    errEl.classList.add("hidden");
    const email = document.getElementById("login-email").value.trim();
    const password = document.getElementById("login-password").value;
    if (!email || !password) {
      errEl.textContent = "Please enter both email and password.";
      errEl.classList.remove("hidden");
      return;
    }
    const btn = document.getElementById("login-submit");
    btn.disabled = true;
    btn.textContent = "Signing In...";
    try {
      const res = await apiFetch("/api/auth/login", {
        method: "POST",
        body: JSON.stringify({ email, password }),
      });
      state.user = res.user;
      showAppShell();
      navigateTo("dashboard");
      showToast(`Welcome back, ${res.user.full_name}!`, "success");
    } catch (err) {
      errEl.textContent = err.message;
      errEl.classList.remove("hidden");
    } finally {
      btn.disabled = false;
      btn.textContent = "Sign In";
    }
  });

  // Demo login button
  document.getElementById("demo-login-btn").addEventListener("click", async () => {
    document.getElementById("login-email").value = "alex@careerpilot.edu";
    document.getElementById("login-password").value = "CareerPilot2026!";
    document.getElementById("login-form").dispatchEvent(new Event("submit"));
  });

  // Register submit
  document.getElementById("register-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const errEl = document.getElementById("register-error");
    errEl.classList.add("hidden");
    const full_name = document.getElementById("reg-name").value.trim();
    const email = document.getElementById("reg-email").value.trim();
    const password = document.getElementById("reg-password").value;

    if (full_name.length < 2) {
      errEl.textContent = "Full name must be at least 2 characters.";
      errEl.classList.remove("hidden");
      return;
    }
    if (!email.includes("@")) {
      errEl.textContent = "Please enter a valid email address.";
      errEl.classList.remove("hidden");
      return;
    }
    if (password.length < 8) {
      errEl.textContent = "Password must be at least 8 characters.";
      errEl.classList.remove("hidden");
      return;
    }

    const btn = document.getElementById("register-submit");
    btn.disabled = true;
    btn.textContent = "Creating Account...";
    try {
      const res = await apiFetch("/api/auth/register", {
        method: "POST",
        body: JSON.stringify({ full_name, email, password }),
      });
      state.user = res.user;
      showAppShell();
      navigateTo("profile");
      showToast("Account created! Complete your profile to begin.", "success");
    } catch (err) {
      errEl.textContent = err.message;
      errEl.classList.remove("hidden");
    } finally {
      btn.disabled = false;
      btn.textContent = "Create Student Account";
    }
  });

  // Logout
  document.getElementById("logout-btn").addEventListener("click", async () => {
    try {
      await apiFetch("/api/auth/logout", { method: "POST" });
    } catch {
      // Ignore
    }
    state.user = null;
    showAuthScreen();
    showToast("Signed out.", "info");
  });

  // Sidebar navigation
  document.querySelectorAll(".nav-item").forEach((btn) => {
    btn.addEventListener("click", () => navigateTo(btn.dataset.route));
  });

  // Mobile menu
  document.getElementById("mobile-menu-btn").addEventListener("click", () => {
    document.getElementById("sidebar").classList.add("open");
    document.getElementById("sidebar-overlay").classList.remove("hidden");
  });
  document.getElementById("sidebar-overlay").addEventListener("click", closeMobileSidebar);

  // Hash navigation
  window.addEventListener("hashchange", () => {
    if (!state.user) return;
    const route = location.hash.replace("#", "");
    if (ROUTE_META[route] && route !== state.currentRoute) {
      navigateTo(route);
    }
  });

  refreshHealthAndUser();
});
