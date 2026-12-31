import { api, ApiError } from "../core/api.js";
import { endpoints } from "../core/endpoints.js";
import { escapeHtml, setBusy, toast } from "../core/ui.js";

const $ = (id) => document.getElementById(id);
const dialog = $("workspace-dialog");
const form = $("workspace-form");
const dialogMessage = $("workspace-dialog-message");
const passwordDialog = $("admin-password-dialog");
const passwordForm = $("admin-password-form");
const passwordMessage = $("admin-password-message");
const search = $("workspace-search");
const statusFilter = $("workspace-status");
let users = [];
let options = { roles: [], departments: [], semesters: [] };
let passwordUser = null;

$("workspace-title").textContent = "User accounts";
$("workspace-description").textContent = "Create database-backed accounts for Students, Mentors, Staff, HODs, and Admins.";
$("workspace-list-title").textContent = "Accounts";
$("workspace-list-description").textContent = "Search accounts and filter by active status.";
$("workspace-add").querySelector("span").textContent = "Add user";
statusFilter.setAttribute("aria-label", "Filter accounts by status");

function renderMetrics() {
  const active = users.filter((user) => user.status === "Active").length;
  const counts = Object.fromEntries(
    options.roles.map((role) => [role, users.filter((user) => user.role === role).length])
  );
  $("workspace-metrics").innerHTML = [
    ["Accounts", users.length, "In the database"],
    ["Active", active, "Enabled accounts"],
    ["Students", counts.student || 0, "Student profiles"],
    ["Staff and faculty", (counts.staff || 0) + (counts.mentor || 0) + (counts.hod || 0), "Mentor, Staff, HOD"],
  ].map(([label, value, note]) => `
    <article class="workspace-metric">
      <span class="workspace-metric-label">${escapeHtml(label)}</span>
      <strong class="workspace-metric-value">${escapeHtml(value)}</strong>
      <span class="workspace-metric-note">${escapeHtml(note)}</span>
    </article>
  `).join("");
}

function filteredUsers() {
  const query = search.value.trim().toLowerCase();
  return users.filter((user) =>
    (!statusFilter.value || user.status === statusFilter.value) &&
    (!query || `${user.full_name} ${user.email} ${user.role} ${user.department}`.toLowerCase().includes(query))
  );
}

function renderUsers() {
  const rows = filteredUsers();
  $("workspace-count").textContent = `${rows.length} of ${users.length} accounts`;
  $("workspace-table-head").innerHTML = `
    <tr>
      <th scope="col">Name</th><th scope="col">Email</th>
      <th scope="col">Role</th><th scope="col">Department</th><th scope="col">Status</th><th scope="col">Actions</th>
    </tr>`;
  $("workspace-table-body").innerHTML = rows.map((user) => `
    <tr>
      <td>${escapeHtml(user.full_name)}</td>
      <td>${escapeHtml(user.email)}</td>
      <td>${escapeHtml(user.role.toUpperCase())}</td>
      <td>${escapeHtml(user.department)}</td>
      <td><span class="record-status ${user.status === "Active" ? "ok" : "warn"}">${escapeHtml(user.status)}</span></td>
      <td><button class="btn btn-outline-secondary btn-sm" type="button" data-change-password="${escapeHtml(user.id)}">Change password</button></td>
    </tr>
  `).join("");
  $("workspace-empty").classList.toggle("d-none", rows.length > 0);
  $("workspace-table-wrap").classList.toggle("d-none", rows.length === 0);
  if (!rows.length) $("workspace-empty").textContent = users.length ? "No accounts match these filters." : "No database accounts found.";
  renderMetrics();
}

function updateSemesterOptions() {
  const department = form.querySelector('[name="department_id"]');
  const semester = form.querySelector('[name="semester_id"]');
  if (!department || !semester) return;
  const matching = options.semesters.filter((item) => String(item.department_id) === department.value);
  semester.innerHTML = `<option value="">Select semester</option>${matching.map((item) => `
    <option value="${item.id}">${escapeHtml(item.academic_year)} · Term ${escapeHtml(item.term)}${item.is_active ? " · Current" : ""}</option>
  `).join("")}`;
}

function departmentSelect(required = true) {
  return `<label>Department
    <select class="form-select" name="department_id" ${required ? "required" : ""}>
      <option value="">Select department</option>
      ${options.departments.map((item) => `<option value="${item.id}">${escapeHtml(item.name)} (${escapeHtml(item.code)})</option>`).join("")}
    </select>
  </label>`;
}

function renderRoleFields(role) {
  const root = form.querySelector("#role-profile-fields");
  if (!root) return;
  if (role === "student") {
    root.innerHTML = `
      ${departmentSelect()}
      <label>Enrollment number<input class="form-control" name="enrollment_number" maxlength="32" placeholder="Optional; select from imported roster"></label>
      <label>Semester<select class="form-select" name="semester_id"><option value="">Not assigned yet</option></select></label>
      <label>Roll number<input class="form-control" name="roll_number" maxlength="32"></label>
      <label>Division<input class="form-control" name="division" maxlength="16" placeholder="Optional"></label>
      <label>Guardian name<input class="form-control" name="guardian_name" maxlength="160"></label>
      <label>Guardian country code<input class="form-control" name="guardian_country_code" inputmode="tel" placeholder="+91" maxlength="4"></label>
      <label>Guardian WhatsApp number<input class="form-control" name="guardian_whatsapp_number" type="tel" inputmode="tel" maxlength="32"></label>
      <label class="form-check"><input class="form-check-input" name="guardian_whatsapp_consent" type="checkbox"><span class="form-check-label">Guardian consent recorded</span></label>
      <label class="form-check"><input class="form-check-input" name="guardian_notifications_enabled" type="checkbox"><span class="form-check-label">Enable WhatsApp notifications</span></label>`;
  } else if (role === "mentor") {
    root.innerHTML = `
      ${departmentSelect()}
      <label>Employee number<input class="form-control" name="employee_number" maxlength="32" required></label>
      <label>Maximum mentees<input class="form-control" name="max_mentees" type="number" min="1" max="300" value="30" required></label>`;
  } else if (role === "staff") {
    root.innerHTML = `
      ${departmentSelect()}
      <label>Employee number<input class="form-control" name="employee_number" maxlength="32" required></label>
      <label>Job title<input class="form-control" name="job_title" maxlength="120" required></label>`;
  } else if (role === "hod") {
    root.innerHTML = departmentSelect();
  } else {
    root.innerHTML = `<p class="text-muted mb-0">No additional profile fields are required for an Admin account.</p>`;
  }
  form.querySelector('[name="department_id"]')?.addEventListener("change", updateSemesterOptions);
  updateSemesterOptions();
}

function showDialogMessage(text, isError = true) {
  dialogMessage.textContent = text;
  dialogMessage.className = isError ? "alert alert-danger" : "alert alert-success";
}

function openDialog() {
  dialogMessage.className = "d-none";
  $("workspace-dialog-title").textContent = "Create user account";
  form.innerHTML = `
    <label>Full name<input class="form-control" name="full_name" autocomplete="name" maxlength="160" required></label>
    <label>College email<input class="form-control" name="email" type="email" autocomplete="email" maxlength="254" required></label>
    <label>Role<select class="form-select" name="role" required>
      <option value="">Select role</option>
      ${options.roles.map((role) => `<option value="${escapeHtml(role)}">${escapeHtml(role.toUpperCase())}</option>`).join("")}
    </select></label>
    <div id="role-profile-fields" class="workspace-form"></div>
    <label>Initial password<input class="form-control" name="password" type="password" autocomplete="new-password" minlength="12" maxlength="128" required><span>12–128 characters; it is sent only to the API and stored as a one-way hash.</span></label>
    <label>Confirm initial password<input class="form-control" name="confirm_password" type="password" autocomplete="new-password" minlength="12" maxlength="128" required></label>
    <div class="dialog-form-actions">
      <button class="btn btn-outline-secondary btn-sm" type="button" data-dialog-cancel>Cancel</button>
      <button class="btn btn-primary btn-sm" id="create-user-submit" type="submit">Create account</button>
    </div>`;
  form.querySelector('[name="role"]').addEventListener("change", (event) => renderRoleFields(event.currentTarget.value));
  form.querySelector("[data-dialog-cancel]").addEventListener("click", () => dialog.close());
  if (typeof dialog.showModal === "function") dialog.showModal();
  else toast("This browser does not support the account dialog.", "error");
}

async function createUser(event) {
  event.preventDefault();
  if (!form.reportValidity()) return;
  const values = Object.fromEntries(new FormData(form));
  if (values.password !== values.confirm_password) {
    showDialogMessage("The password entries do not match.");
    return;
  }
  delete values.confirm_password;
  for (const key of ["department_id", "semester_id", "max_mentees"]) {
    if (values[key]) values[key] = Number(values[key]);
  }
  for (const key of ["guardian_whatsapp_consent", "guardian_notifications_enabled"]) {
    values[key] = form.elements.namedItem(key)?.checked === true;
  }

  const button = $("create-user-submit");
  setBusy(button, true, "Creating account");
  try {
    const result = await api.post(endpoints.admin.users, values);
    dialog.close();
    form.reset();
    toast(result.message, "success");
    await loadUsers();
  } catch (error) {
    showDialogMessage(error.message);
  } finally {
    setBusy(button, false);
  }
}

function openPasswordDialog(user) {
  passwordUser = user;
  passwordForm.reset();
  passwordMessage.className = "d-none";
  $("admin-password-user").textContent = `${user.full_name} · ${user.role.toUpperCase()} · ${user.email}`;
  passwordDialog.showModal();
}

async function changeUserPassword(event) {
  event.preventDefault();
  if (!passwordForm.reportValidity()) return;
  const password = passwordForm.elements.password.value;
  if (password !== passwordForm.elements.confirm_password.value) {
    passwordMessage.textContent = "The password entries do not match.";
    passwordMessage.className = "alert alert-danger";
    return;
  }
  const button = $("admin-password-submit");
  setBusy(button, true, "Updating password");
  try {
    const result = await api.post(
      endpoints.admin.userPassword(passwordUser.id),
      { password }
    );
    passwordDialog.close();
    toast(result.message, "success");
    passwordForm.reset();
  } catch (error) {
    passwordMessage.textContent = error.message;
    passwordMessage.className = "alert alert-danger";
  } finally {
    setBusy(button, false);
  }
}

function exportCsv() {
  const columns = ["full_name", "email", "role", "department", "status"];
  const quote = (value) => `"${String(value ?? "").replace(/"/g, '""')}"`;
  const rows = [columns.join(",")];
  users.forEach((user) => rows.push(columns.map((key) => quote(user[key])).join(",")));
  const url = URL.createObjectURL(new Blob([rows.join("\r\n")], { type: "text/csv;charset=utf-8" }));
  const link = document.createElement("a");
  link.href = url;
  link.download = "user-accounts.csv";
  link.click();
  window.setTimeout(() => URL.revokeObjectURL(url), 0);
}

async function loadOptions() {
  const result = await api.get(endpoints.admin.accountOptions);
  options = result;
}

async function loadUsers() {
  const result = await api.get(endpoints.admin.users);
  users = result.items;
  statusFilter.innerHTML = `<option value="">All statuses</option><option>Active</option><option>Inactive</option>`;
  renderUsers();
}

async function init() {
  $("workspace-add").addEventListener("click", openDialog);
  $("workspace-export").addEventListener("click", exportCsv);
  search.addEventListener("input", renderUsers);
  statusFilter.addEventListener("change", renderUsers);
  form.addEventListener("submit", createUser);
  $("workspace-table-body").addEventListener("click", (event) => {
    const button = event.target.closest("[data-change-password]");
    if (button) {
      const user = users.find((item) => item.id === Number(button.dataset.changePassword));
      if (user) openPasswordDialog(user);
    }
  });
  passwordForm.addEventListener("submit", changeUserPassword);
  $("admin-password-cancel").addEventListener("click", () => passwordDialog.close());
  try {
    await loadOptions();
    await loadUsers();
  } catch (error) {
    console.error("Admin account loading failed:", error);
    const guidance = error instanceof ApiError && error.code === "DATABASE_ACCOUNT_REQUIRED"
      ? "Sign in using a database Admin account. An existing database Admin may be prepared with the local set-user-password CLI."
      : error.message;
    $("workspace-table-wrap").classList.add("d-none");
    $("workspace-empty").classList.remove("d-none");
    $("workspace-empty").textContent = guidance;
    $("workspace-add").disabled = true;
    $("workspace-export").disabled = true;
  }
}

init();
