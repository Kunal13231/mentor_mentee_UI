import { api } from "../core/api.js";
import { escapeHtml, formatDateTime, toast } from "../core/ui.js";

const root = document.querySelector("[data-student-page]");
const page = root?.dataset.studentPage;
const $ = (id) => document.getElementById(id);

function readStoredJson(key, fallback) {
  const raw = localStorage.getItem(key);
  if (!raw) return fallback;
  try {
    return JSON.parse(raw);
  } catch (error) {
    console.error(`Invalid saved data for ${key}:`, error);
    toast("Saved preview data could not be read. Sample values are shown.", "error");
    return fallback;
  }
}

function saveJson(key, value) {
  localStorage.setItem(key, JSON.stringify(value));
}

const instructions = [
  { id: "lab", category: "academic", title: "DBMS laboratory record submission", owner: "Department of Computer Science", date: "2026-12-15", body: "Submit the completed laboratory record to the department office before your practical assessment. Make sure each experiment is signed by the subject instructor." },
  { id: "exam", category: "department", title: "End-semester examination readiness", owner: "Academic Office", date: "2026-12-12", body: "Check the examination timetable and your hall-ticket details in the student portal. Contact the academic office promptly if any personal or subject detail is incorrect." },
  { id: "mentor", category: "mentor", title: "Monthly mentor meeting", owner: "Dr. Meera Kulkarni · Mentor", date: "2026-12-10", body: "Bring your attendance summary, current task list and any academic concerns to the monthly mentor meeting. Students who cannot attend should request another time in advance." },
  { id: "project", category: "academic", title: "Mini project review checklist", owner: "Project Coordinator", date: "2026-12-08", body: "The review should include the project objective, initial literature survey, proposed methodology and a short demonstration of current progress." },
  { id: "library", category: "department", title: "Library book renewal reminder", owner: "Central Library", date: "2026-12-05", body: "Please return or renew borrowed books by the due date to avoid late fees and preserve access for other students." },
];

function renderInstructions() {
  const list = $("instruction-list");
  let filter = "all";
  const search = $("instruction-search");
  const render = () => {
    const query = search.value.trim().toLowerCase();
    const filtered = instructions.filter((item) =>
      (filter === "all" || item.category === filter) &&
      `${item.title} ${item.owner} ${item.body}`.toLowerCase().includes(query)
    );
    list.innerHTML = filtered.length ? filtered.map((item) => `
      <article class="instruction-card">
        <div class="instruction-mark ${escapeHtml(item.category)}"><i class="fa-solid ${item.category === "mentor" ? "fa-user-tie" : item.category === "department" ? "fa-building-columns" : "fa-book-open"}" aria-hidden="true"></i></div>
        <div class="instruction-copy">
          <div class="instruction-meta"><span>${escapeHtml(item.category)}</span><time datetime="${escapeHtml(item.date)}">${new Date(`${item.date}T00:00:00`).toLocaleDateString("en-IN", { day: "numeric", month: "short", year: "numeric" })}</time></div>
          <h3>${escapeHtml(item.title)}</h3><p class="instruction-owner">${escapeHtml(item.owner)}</p>
          <details><summary>Read instruction</summary><p>${escapeHtml(item.body)}</p></details>
        </div>
      </article>`).join("") : `<div class="student-empty"><i class="fa-regular fa-folder-open" aria-hidden="true"></i>No instructions match your search.</div>`;
  };
  search.addEventListener("input", render);
  root.querySelectorAll("[data-instruction-filter]").forEach((button) => {
    button.addEventListener("click", () => {
      filter = button.dataset.instructionFilter;
      root.querySelectorAll("[data-instruction-filter]").forEach((item) => item.classList.toggle("is-active", item === button));
      render();
    });
  });
  render();
}

function renderTasks(items) {
  const list = $("task-list");
  const statuses = readStoredJson("ms.student.tasks", {});
  let filter = "all";
  const search = $("task-search");
  const today = new Date();
  today.setHours(0, 0, 0, 0);
  const dueSoon = (task) => {
    const due = new Date(task.due_at);
    const days = (due.setHours(0, 0, 0, 0) - today.getTime()) / 86400000;
    return days >= 0 && days <= 7;
  };
  const render = () => {
    const query = search.value.trim().toLowerCase();
    const filtered = items.filter((task, index) => {
      const id = task.id || `${task.title}-${index}`;
      const done = Boolean(statuses[id]);
      return (filter === "all" || (filter === "completed" ? done : filter === "due" ? !done && dueSoon(task) : !done)) &&
        `${task.title} ${task.course || ""}`.toLowerCase().includes(query);
    });
    list.innerHTML = filtered.length ? filtered.map((task, index) => {
      const id = task.id || `${task.title}-${items.indexOf(task)}`;
      const done = Boolean(statuses[id]);
      return `<article class="task-card ${done ? "is-complete" : ""}">
        <label class="task-check"><input type="checkbox" data-task-id="${escapeHtml(id)}" ${done ? "checked" : ""} aria-label="Mark ${escapeHtml(task.title)} complete"><span class="checkmark"></span></label>
        <div class="task-copy"><div class="task-meta"><span>${escapeHtml(task.course || "Academic task")}</span><span class="task-status ${done ? "complete" : dueSoon(task) ? "due" : ""}">${done ? "Completed" : dueSoon(task) ? "Due soon" : "In progress"}</span></div><h3>${escapeHtml(task.title)}</h3><p>Due ${escapeHtml(formatDateTime(task.due_at))}</p></div>
        <i class="fa-solid ${done ? "fa-circle-check" : "fa-arrow-up-right-from-square"} task-end-icon" aria-hidden="true"></i>
      </article>`;
    }).join("") : `<div class="student-empty"><i class="fa-regular fa-circle-check" aria-hidden="true"></i>No tasks match this view.</div>`;
    const completed = items.filter((task, index) => Boolean(statuses[task.id || `${task.title}-${index}`])).length;
    $("task-open-count").textContent = items.length - completed;
    $("task-done-count").textContent = completed;
    $("task-due-count").textContent = items.filter((task, index) => !statuses[task.id || `${task.title}-${index}`] && dueSoon(task)).length;
    list.querySelectorAll("[data-task-id]").forEach((checkbox) => checkbox.addEventListener("change", () => {
      statuses[checkbox.dataset.taskId] = checkbox.checked;
      saveJson("ms.student.tasks", statuses);
      render();
    }));
  };
  search.addEventListener("input", render);
  root.querySelectorAll("[data-task-filter]").forEach((button) => button.addEventListener("click", () => {
    filter = button.dataset.taskFilter;
    root.querySelectorAll("[data-task-filter]").forEach((item) => item.classList.toggle("is-active", item === button));
    render();
  }));
  render();
}

async function initTasks() {
  try {
    const result = await api.get("/api/tasks", { mine: 1, per_page: 50 });
    renderTasks(result.items || []);
  } catch (error) {
    console.error("Student tasks loading error:", error);
    $("task-list").innerHTML = `<div class="student-empty is-error"><i class="fa-solid fa-circle-exclamation" aria-hidden="true"></i>Tasks could not be loaded. Please try again later.</div>`;
  }
}

function renderNotifications(items) {
  const list = $("notification-list");
  const saved = readStoredJson("ms.student.notifications", {});
  const state = {
    read: Array.isArray(saved.read) ? saved.read : [],
    archived: Array.isArray(saved.archived) ? saved.archived : [],
  };
  let filter = "all";
  const idFor = (item, index) => item.id || `${item.title}-${index}`;
  const render = () => {
    const active = items.filter((item, index) => !state.archived.includes(idFor(item, index)));
    const unreadCount = active.filter((item, index) => !item.is_read && !state.read.includes(idFor(item, index))).length;
    $("notification-unread-count").textContent = `${unreadCount} unread`;
    const filtered = active.filter((item, index) => {
      const read = item.is_read || state.read.includes(idFor(item, index));
      return filter === "all" || (filter === "read" ? read : !read);
    });
    list.innerHTML = filtered.length ? filtered.map((item) => {
      const index = items.indexOf(item);
      const id = idFor(item, index);
      const read = item.is_read || state.read.includes(id);
      return `<article class="notification-card ${read ? "" : "is-unread"}">
        <span class="notification-icon"><i class="fa-solid ${item.title.toLowerCase().includes("attendance") ? "fa-calendar-check" : item.title.toLowerCase().includes("assignment") ? "fa-list-check" : "fa-bullhorn"}" aria-hidden="true"></i></span>
        <div class="notification-copy"><div class="notification-meta"><span>${read ? "Read" : "New update"}</span><time>${escapeHtml(formatDateTime(item.created_at))}</time></div><h3>${escapeHtml(item.title)}</h3><p>${escapeHtml(item.message)}</p>
        <div class="notification-actions">${read ? "" : `<button type="button" class="text-action" data-read-id="${escapeHtml(id)}">Mark as read</button>`}<button type="button" class="text-action archive-action" data-archive-id="${escapeHtml(id)}">Archive</button></div></div>
      </article>`;
    }).join("") : `<div class="student-empty"><i class="fa-regular fa-bell-slash" aria-hidden="true"></i>No notifications in this view.</div>`;
    list.querySelectorAll("[data-read-id]").forEach((button) => button.addEventListener("click", () => {
      if (!state.read.includes(button.dataset.readId)) state.read.push(button.dataset.readId);
      saveJson("ms.student.notifications", state);
      render();
    }));
    list.querySelectorAll("[data-archive-id]").forEach((button) => button.addEventListener("click", () => {
      if (!state.archived.includes(button.dataset.archiveId)) state.archived.push(button.dataset.archiveId);
      saveJson("ms.student.notifications", state);
      render();
    }));
  };
  root.querySelectorAll("[data-notification-filter]").forEach((button) => button.addEventListener("click", () => {
    filter = button.dataset.notificationFilter;
    root.querySelectorAll("[data-notification-filter]").forEach((item) => item.classList.toggle("is-active", item === button));
    render();
  }));
  $("mark-all-read").addEventListener("click", () => {
    items.forEach((item, index) => {
      const id = idFor(item, index);
      if (!state.read.includes(id)) state.read.push(id);
    });
    saveJson("ms.student.notifications", state);
    render();
  });
  render();
}

async function initNotifications() {
  try {
    const result = await api.get("/api/notifications", { per_page: 50 });
    renderNotifications(result.items || []);
  } catch (error) {
    console.error("Student notifications loading error:", error);
    $("notification-list").innerHTML = `<div class="student-empty is-error"><i class="fa-solid fa-circle-exclamation" aria-hidden="true"></i>Notifications could not be loaded. Please try again later.</div>`;
  }
}

function initProfile() {
  const form = $("profile-form");
  const fields = ["name", "email", "phone", "emergency"];
  const phonePattern = /^[+0-9 ()-]{8,20}$/;
  const saved = readStoredJson("ms.student.profile", null);
  if (saved) fields.forEach((field) => {
    const input = $(`profile-${field}`);
    if (typeof saved[field] === "string") input.value = saved[field];
  });
  const syncName = () => {
    $("profile-display-name").textContent = $("profile-name").value.trim() || "Student";
    $("profile-avatar").textContent = $("profile-display-name").textContent.split(/\s+/).slice(0, 2).map((part) => part[0]).join("").toUpperCase();
  };
  const validatePhone = (input) => {
    const invalid = input.value !== "" && !phonePattern.test(input.value);
    input.setCustomValidity(invalid ? "Use 8–20 digits, spaces, parentheses, or a leading plus sign." : "");
  };
  ["profile-phone", "profile-emergency"].forEach((id) => {
    const input = $(id);
    input.addEventListener("input", () => validatePhone(input));
    validatePhone(input);
  });
  $("profile-name").addEventListener("input", syncName);
  form.addEventListener("submit", (event) => {
    event.preventDefault();
    if (!form.reportValidity()) return;
    saveJson("ms.student.profile", Object.fromEntries(fields.map((field) => [field, $(`profile-${field}`).value.trim()])));
    syncName();
    $("profile-save-status").textContent = "Preview profile saved in this browser.";
    toast("Profile preview saved locally.", "success");
  });
  form.addEventListener("reset", () => {
    window.setTimeout(() => {
      syncName();
      $("profile-save-status").textContent = "";
    });
  });
  syncName();
}

if (page === "instructions") renderInstructions();
if (page === "tasks") initTasks();
if (page === "notifications") initNotifications();
if (page === "profile") initProfile();
