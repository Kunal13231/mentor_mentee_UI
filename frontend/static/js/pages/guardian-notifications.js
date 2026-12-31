import { api } from "../core/api.js";
import { endpoints } from "../core/endpoints.js";
import { escapeHtml, formatDateTime, setBusy, toast } from "../core/ui.js";

const $ = (id) => document.getElementById(id);
const notificationPageSize = 10;
const guardianPageSize = 10;
let notificationPage = 1;
let guardianPage = 1;
let notificationTotal = 0;
let guardianTotal = 0;
let editedStudentId = null;
const dialog = $("guardian-dialog");
const guardianForm = $("guardian-form");
const dialogMessage = $("guardian-dialog-message");

function renderStats(stats) {
  const values = [
    ["Total notifications", stats.total, "All recorded outcomes"],
    ["Sent", stats.sent, "Accepted by Meta"],
    ["Delivered", stats.delivered, "Delivered or read"],
    ["Failed", stats.failed, "Requires review"],
    ["Pending", stats.pending, "Queued or processing"],
  ];
  $("guardian-metrics").innerHTML = values.map(([label, value, note]) => `
    <article class="workspace-metric">
      <span class="workspace-metric-label">${escapeHtml(label)}</span>
      <strong class="workspace-metric-value">${escapeHtml(value)}</strong>
      <span class="workspace-metric-note">${escapeHtml(note)}</span>
    </article>
  `).join("");
}

function renderNotificationRows(items) {
  $("notification-rows").innerHTML = items.map((item) => `
    <tr>
      <td><strong>${escapeHtml(item.student_name)}</strong><small class="guardian-subtext">${escapeHtml(item.roll_number)}${item.error_message ? ` · ${escapeHtml(item.error_message)}` : ""}</small></td>
      <td>${escapeHtml(item.guardian_number || "—")}</td>
      <td>${escapeHtml(item.attendance_date)}</td>
      <td><span class="guardian-status ${escapeHtml(item.status)}">${escapeHtml(item.status)}</span></td>
      <td>${escapeHtml(formatDateTime(item.timestamp))}</td>
      <td>${item.can_retry ? `<button class="btn btn-outline-primary btn-sm guardian-row-action" type="button" data-retry-id="${escapeHtml(item.id)}">Retry</button>` : "—"}</td>
    </tr>
  `).join("");
  $("notification-empty").classList.toggle("d-none", items.length > 0);
  $("notification-count").textContent = `${items.length ? (notificationPage - 1) * notificationPageSize + 1 : 0}–${Math.min(notificationPage * notificationPageSize, notificationTotal)} of ${notificationTotal}`;
  $("notification-page").textContent = `Page ${notificationPage} of ${Math.max(1, Math.ceil(notificationTotal / notificationPageSize))}`;
  $("notification-previous").disabled = notificationPage <= 1;
  $("notification-next").disabled = notificationPage * notificationPageSize >= notificationTotal;
}

async function loadNotifications() {
  const result = await api.get(endpoints.admin.guardianNotifications, {
    q: $("notification-search").value.trim(),
    status: $("notification-status").value,
    date_from: $("notification-date-from").value,
    date_to: $("notification-date-to").value,
    page: notificationPage,
    per_page: notificationPageSize,
  });
  notificationTotal = result.total;
  renderStats(result.stats);
  renderNotificationRows(result.items);
  const mock = result.mode === "mock";
  $("guardian-mode-note").innerHTML = mock
    ? '<i class="fa-solid fa-circle-info" aria-hidden="true"></i><span><strong>Mock mode is active.</strong> The worker records mocked outcomes and never contacts Meta. Set up and approve a Utility template before enabling Cloud mode.</span>'
    : result.mode === "cloud" && result.configuration_valid
      ? `<i class="fa-solid fa-shield-halved" aria-hidden="true"></i><span><strong>Cloud mode is configured.</strong> Only explicitly finalized absences with valid guardian consent and contact details are queued. Webhook URL: ${escapeHtml(result.webhook_url || "not configured")}.</span>`
      : `<i class="fa-solid fa-triangle-exclamation" aria-hidden="true"></i><span><strong>WhatsApp configuration is not ready.</strong> No Cloud API request can be sent. ${escapeHtml(result.configuration_error || "Set WHATSAPP_MODE to mock or complete the Cloud mode settings.")}</span>`;
}

function renderGuardianRows(items) {
  $("guardian-rows").innerHTML = items.map((item) => `
    <tr>
      <td><strong>${escapeHtml(item.student_name)}</strong><small class="guardian-subtext">${escapeHtml(item.roll_number)}</small></td>
      <td>${escapeHtml(item.guardian_name || "—")}</td>
      <td>${escapeHtml(item.guardian_number || "—")}</td>
      <td>${item.consent ? "Recorded" : "Missing"}</td>
      <td>${item.enabled ? "Enabled" : "Disabled"}</td>
      <td><button class="btn btn-outline-primary btn-sm guardian-row-action" type="button" data-edit-student="${escapeHtml(item.student_id)}">Edit</button></td>
    </tr>
  `).join("");
  $("guardian-empty").classList.toggle("d-none", items.length > 0);
  $("guardian-count").textContent = `${items.length ? (guardianPage - 1) * guardianPageSize + 1 : 0}–${Math.min(guardianPage * guardianPageSize, guardianTotal)} of ${guardianTotal}`;
  $("guardian-page").textContent = `Page ${guardianPage} of ${Math.max(1, Math.ceil(guardianTotal / guardianPageSize))}`;
  $("guardian-previous").disabled = guardianPage <= 1;
  $("guardian-next").disabled = guardianPage * guardianPageSize >= guardianTotal;
}

async function loadGuardians() {
  const result = await api.get(endpoints.admin.guardianContacts, {
    q: $("guardian-search").value.trim(),
    page: guardianPage,
    per_page: guardianPageSize,
  });
  guardianTotal = result.total;
  renderGuardianRows(result.items);
}

function showPageError(targetId, message) {
  const target = $(targetId);
  target.textContent = message;
  target.classList.remove("d-none");
}

async function refreshNotifications() {
  try {
    await loadNotifications();
  } catch (error) {
    showPageError("notification-empty", error.message);
  }
}

async function refreshGuardians() {
  try {
    await loadGuardians();
  } catch (error) {
    showPageError("guardian-empty", error.message);
  }
}

function setDialogMessage(message, isError = true) {
  dialogMessage.textContent = message;
  dialogMessage.className = isError ? "alert alert-danger" : "alert alert-success";
}

async function openGuardianEditor(studentId) {
  try {
    const student = await api.get(endpoints.admin.guardianContact(studentId));
    editedStudentId = studentId;
    $("guardian-dialog-student").textContent = `${student.student_name} · ${student.roll_number}`;
    guardianForm.elements.namedItem("guardian_name").value = student.guardian_name;
    guardianForm.elements.namedItem("guardian_country_code").value = student.guardian_country_code;
    const fullNumber = student.guardian_whatsapp_number;
    const countryCode = student.guardian_country_code;
    guardianForm.elements.namedItem("guardian_whatsapp_number").value =
      fullNumber && countryCode && fullNumber.startsWith(countryCode)
        ? fullNumber.slice(countryCode.length)
        : fullNumber;
    guardianForm.elements.namedItem("guardian_whatsapp_consent").checked =
      student.guardian_whatsapp_consent;
    guardianForm.elements.namedItem("guardian_notifications_enabled").checked =
      student.guardian_notifications_enabled;
    dialogMessage.className = "d-none";
    if (typeof dialog.showModal === "function") dialog.showModal();
    else toast("This browser does not support the guardian editor.", "error");
  } catch (error) {
    toast(error.message, "error");
  }
}

async function saveGuardian(event) {
  event.preventDefault();
  if (!guardianForm.reportValidity() || editedStudentId === null) return;
  const values = Object.fromEntries(new FormData(guardianForm));
  values.guardian_whatsapp_consent =
    guardianForm.elements.namedItem("guardian_whatsapp_consent").checked;
  values.guardian_notifications_enabled =
    guardianForm.elements.namedItem("guardian_notifications_enabled").checked;
  const button = $("guardian-save");
  setBusy(button, true, "Saving");
  try {
    const result = await api.put(
      endpoints.admin.guardianContact(editedStudentId),
      values
    );
    dialog.close();
    toast(result.message, "success");
    await refreshGuardians();
  } catch (error) {
    setDialogMessage(error.message);
  } finally {
    setBusy(button, false);
  }
}

async function retryNotification(button) {
  setBusy(button, true, "Queueing");
  try {
    const result = await api.post(
      endpoints.admin.guardianNotificationRetry(button.dataset.retryId),
      {}
    );
    toast(result.message, "success");
    await refreshNotifications();
  } catch (error) {
    toast(error.message, "error");
  } finally {
    setBusy(button, false);
  }
}

function bindEvents() {
  $("notification-search").addEventListener("input", () => {
    notificationPage = 1;
    refreshNotifications();
  });
  for (const id of ["notification-status", "notification-date-from", "notification-date-to"]) {
    $(id).addEventListener("change", () => {
      notificationPage = 1;
      refreshNotifications();
    });
  }
  $("notification-previous").addEventListener("click", () => {
    notificationPage -= 1;
    refreshNotifications();
  });
  $("notification-next").addEventListener("click", () => {
    notificationPage += 1;
    refreshNotifications();
  });
  $("notification-rows").addEventListener("click", (event) => {
    const button = event.target.closest("[data-retry-id]");
    if (button) retryNotification(button);
  });
  $("guardian-search").addEventListener("input", () => {
    guardianPage = 1;
    refreshGuardians();
  });
  $("guardian-previous").addEventListener("click", () => {
    guardianPage -= 1;
    refreshGuardians();
  });
  $("guardian-next").addEventListener("click", () => {
    guardianPage += 1;
    refreshGuardians();
  });
  $("guardian-rows").addEventListener("click", (event) => {
    const button = event.target.closest("[data-edit-student]");
    if (button) openGuardianEditor(Number(button.dataset.editStudent));
  });
  guardianForm.addEventListener("submit", saveGuardian);
  $("guardian-dialog-cancel").addEventListener("click", () => dialog.close());
}

bindEvents();
refreshNotifications();
refreshGuardians();
