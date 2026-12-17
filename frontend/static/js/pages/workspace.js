import { escapeHtml, toast } from "../core/ui.js";

const root = document.querySelector("[data-workspace-role]");
const role = root.dataset.workspaceRole;
const page = root.dataset.workspacePage;
const $ = (id) => document.getElementById(id);

const fields = (...items) => items.map(([key, label]) => ({ key, label }));
const metric = (label, value, note) => ({ label, value, note });
const make = (description, metrics, columns, rows, options = {}) => ({
  description, metrics, columns, rows,
  listTitle: options.listTitle || "Records",
  listDescription: options.listDescription || "Search, filter and review sample records.",
  addFields: options.addFields || [],
  addLabel: options.addLabel || "Add record",
  actions: options.actions !== false,
});

const pages = {
  "mentor/attendance": make("Review attendance trends for your assigned mentees and follow up on students who may need support.", [metric("Class average", "82%", "Assigned mentees"), metric("Below 75%", "3", "Needs a check-in"), metric("Sessions this week", "18", "Across 4 subjects")],
    fields(["date", "Date"], ["subject", "Subject"], ["group", "Group"], ["attendance", "Attendance"], ["status", "Follow-up"]),
    [{ date: "Today", subject: "Database Systems", group: "CS · Division A", attendance: "88%", status: "Reviewed" }, { date: "Yesterday", subject: "Computer Networks", group: "CS · Division A", attendance: "71%", status: "Follow-up" }, { date: "12 Dec", subject: "Artificial Intelligence", group: "CS · Division B", attendance: "79%", status: "Reviewed" }], { actions: false, listTitle: "Attendance overview" }),
  "mentor/instructions": make("Share timely academic guidance with your mentees and keep published instructions easy to review.", [metric("Published", "8", "This term"), metric("Acknowledged", "21 / 26", "Mentee responses"), metric("Drafts", "2", "Not yet published")],
    fields(["title", "Instruction"], ["audience", "Audience"], ["issued", "Issued"], ["status", "Status"]),
    [{ title: "Examination readiness", audience: "All mentees", issued: "15 Dec", status: "Published" }, { title: "Project review checklist", audience: "CS · Division A", issued: "12 Dec", status: "Published" }, { title: "Monthly mentor meeting", audience: "All mentees", issued: "10 Dec", status: "Draft" }], { addLabel: "New instruction", addFields: [["title", "Instruction title"], ["audience", "Audience"]] }),
  "mentor/broadcast": make("Send a demo announcement to a selected mentee group. This preview does not deliver messages.", [metric("Sent this month", "5", "Sample broadcasts"), metric("Recipients", "26", "Assigned mentees"), metric("Drafts", "1", "Ready to review")],
    fields(["title", "Announcement"], ["audience", "Audience"], ["sent", "Sent"], ["status", "Status"]),
    [{ title: "Project review dates", audience: "All mentees", sent: "14 Dec", status: "Sent" }, { title: "Attendance check-in", audience: "3 mentees", sent: "11 Dec", status: "Sent" }, { title: "Winter break schedule", audience: "All mentees", sent: "—", status: "Draft" }], { addLabel: "Compose broadcast", addFields: [["title", "Announcement"], ["audience", "Audience"]] }),
  "mentor/tasks": make("Track follow-ups assigned to your mentees and record progress during mentor meetings.", [metric("Open", "6", "Across assigned mentees"), metric("Due this week", "3", "Upcoming follow-ups"), metric("Completed", "14", "This term")],
    fields(["title", "Task"], ["assignee", "Student"], ["due", "Due"], ["status", "Status"]),
    [{ title: "Book a mentor check-in", assignee: "Rahul Patil", due: "18 Dec", status: "Open" }, { title: "Review project abstract", assignee: "Sneha Kulkarni", due: "20 Dec", status: "In progress" }, { title: "Attendance action plan", assignee: "Amit Shinde", due: "22 Dec", status: "Open" }], { addLabel: "Assign follow-up", addFields: [["title", "Task title"], ["assignee", "Student"], ["due", "Due date"]] }),
  "mentor/notifications": make("Review updates that need your attention and keep your mentee communication organised.", [metric("Unread", "4", "Since your last visit"), metric("Mentor requests", "2", "Awaiting a response"), metric("Recent updates", "12", "This month")],
    fields(["title", "Update"], ["from", "From"], ["received", "Received"], ["status", "Status"]),
    [{ title: "Meeting request", from: "Rahul Patil", received: "Today", status: "Unread" }, { title: "Task completed", from: "Sneha Kulkarni", received: "Yesterday", status: "Read" }, { title: "Attendance alert", from: "System preview", received: "12 Dec", status: "Unread" }], { actions: false, listTitle: "Recent updates" }),
  "mentor/reports": make("Review high-level academic snapshots for your mentees. Values shown are sample data.", [metric("Attendance average", "82%", "Assigned mentees"), metric("Tasks completed", "14", "This term"), metric("At-risk mentees", "3", "Below threshold")],
    fields(["report", "Report"], ["period", "Period"], ["updated", "Last updated"], ["status", "Status"]),
    [{ report: "Mentee attendance summary", period: "Current term", updated: "15 Dec", status: "Ready" }, { report: "Task completion overview", period: "Current term", updated: "12 Dec", status: "Ready" }, { report: "Mentor meeting log", period: "December", updated: "10 Dec", status: "Draft" }], { actions: false, listTitle: "Available reports" }),
  "staff/attendance": make("View sample class attendance records and review the sessions assigned to you.", [metric("Sessions today", "4", "Across your timetable"), metric("Attendance average", "89%", "Sample records"), metric("Pending reviews", "1", "Needs confirmation")],
    fields(["date", "Date"], ["subject", "Subject"], ["section", "Section"], ["attendance", "Attendance"], ["status", "Record"]),
    [{ date: "Today", subject: "Database Systems", section: "CS · A", attendance: "88%", status: "Recorded" }, { date: "Today", subject: "Computer Networks", section: "CS · B", attendance: "91%", status: "Recorded" }, { date: "Yesterday", subject: "Software Engineering", section: "CS · A", attendance: "86%", status: "Pending" }], { actions: false, listTitle: "Assigned sessions" }),
  "staff/tasks": make("Prioritise assigned academic and administrative work, and keep status updates in one view.", [metric("Assigned to me", "7", "Open tasks"), metric("Due soon", "2", "Next 7 days"), metric("Completed", "11", "This month")],
    fields(["title", "Task"], ["department", "Department"], ["due", "Due"], ["status", "Status"]),
    [{ title: "Prepare examination room list", department: "Academic Office", due: "19 Dec", status: "Open" }, { title: "Submit weekly attendance summary", department: "Computer Science", due: "20 Dec", status: "In progress" }, { title: "Update laboratory inventory", department: "Computer Science", due: "23 Dec", status: "Open" }], { addLabel: "Add task", addFields: [["title", "Task title"], ["department", "Department"], ["due", "Due date"]] }),
  "staff/notifications": make("Keep up with department notices and administrative updates relevant to your role.", [metric("Unread", "3", "Requires review"), metric("Department notices", "6", "This month"), metric("Last update", "Today", "Sample activity")],
    fields(["title", "Notice"], ["from", "From"], ["received", "Received"], ["status", "Status"]),
    [{ title: "Examination duty roster", from: "Academic Office", received: "Today", status: "Unread" }, { title: "Staff meeting agenda", from: "Department Office", received: "13 Dec", status: "Read" }, { title: "Laboratory access hours", from: "Facilities", received: "11 Dec", status: "Unread" }], { actions: false, listTitle: "Recent notices" }),
  "hod/students": make("Monitor student records across the department and identify cohorts that may need additional support.", [metric("Students", "420", "Across 8 divisions"), metric("Attendance average", "86.4%", "Current term"), metric("Needs attention", "28", "Below 75%")],
    fields(["roll", "Roll No."], ["name", "Student"], ["program", "Program"], ["attendance", "Attendance"], ["status", "Standing"]),
    [{ roll: "CS21001", name: "Aarav Deshmukh", program: "Computer Science", attendance: "88%", status: "Good" }, { roll: "CS21002", name: "Sneha Kulkarni", program: "Computer Science", attendance: "73%", status: "Review" }, { roll: "IT21014", name: "Riya Nair", program: "Information Technology", attendance: "91%", status: "Good" }], { actions: false, listTitle: "Department students" }),
  "hod/staff": make("Review department staffing and teaching responsibilities at a glance.", [metric("Teaching staff", "32", "Active this term"), metric("Sections covered", "24", "Across programmes"), metric("Duty conflicts", "1", "Needs attention")],
    fields(["name", "Staff member"], ["department", "Department"], ["assignment", "Assignment"], ["status", "Status"]),
    [{ name: "Dr. Meera Kulkarni", department: "Computer Science", assignment: "Mentor · Division A", status: "Active" }, { name: "Prof. Vikram Shah", department: "Computer Science", assignment: "DBMS · Divisions A/B", status: "Active" }, { name: "Ms. Ananya Rao", department: "Information Technology", assignment: "Lab coordination", status: "Review" }], { actions: false, listTitle: "Staff directory" }),
  "hod/attendance": make("Compare attendance performance across the department and focus on low-attendance cohorts.", [metric("Department average", "86.4%", "Current term"), metric("Below threshold", "28", "Students"), metric("Sessions recorded", "1,248", "This month")],
    fields(["division", "Division"], ["students", "Students"], ["average", "Average"], ["status", "Status"]),
    [{ division: "Computer Science · A", students: "54", average: "88%", status: "On track" }, { division: "Computer Science · B", students: "52", average: "79%", status: "Review" }, { division: "Information Technology · A", students: "48", average: "91%", status: "On track" }], { actions: false, listTitle: "Division attendance" }),
  "hod/tasks": make("Coordinate department actions and follow up on work awaiting completion.", [metric("Open actions", "12", "Department-wide"), metric("Due this week", "4", "Upcoming"), metric("Completed", "31", "This month")],
    fields(["title", "Action"], ["owner", "Owner"], ["due", "Due"], ["status", "Status"]),
    [{ title: "Review low-attendance action plans", owner: "Mentor coordinators", due: "19 Dec", status: "In progress" }, { title: "Approve laboratory schedule", owner: "Lab coordinator", due: "20 Dec", status: "Open" }, { title: "Confirm examination duty roster", owner: "Academic Office", due: "22 Dec", status: "Open" }], { addLabel: "Create action", addFields: [["title", "Action title"], ["owner", "Owner"], ["due", "Due date"]] }),
  "hod/analytics": make("Review department-level indicators. All figures on this preview are illustrative, not official analytics.", [metric("Attendance", "86.4%", "Sample department average"), metric("Task completion", "78%", "Sample term progress"), metric("Student count", "420", "Sample active enrolment")],
    fields(["indicator", "Indicator"], ["current", "Current value"], ["previous", "Previous period"], ["status", "Trend"]),
    [{ indicator: "Attendance", current: "86.4%", previous: "84.8%", status: "Improving" }, { indicator: "Task completion", current: "78%", previous: "74%", status: "Improving" }, { indicator: "At-risk students", current: "28", previous: "31", status: "Improving" }], { actions: false, listTitle: "Department indicators" }),
  "hod/reports": make("Browse departmental summaries prepared for academic review and planning.", [metric("Ready reports", "4", "Current term"), metric("Last refreshed", "Today", "Sample data"), metric("Pending review", "1", "Department office")],
    fields(["report", "Report"], ["period", "Period"], ["updated", "Updated"], ["status", "Status"]),
    [{ report: "Department attendance summary", period: "Current term", updated: "15 Dec", status: "Ready" }, { report: "Student cohort overview", period: "December", updated: "13 Dec", status: "Ready" }, { report: "Staff workload snapshot", period: "Current term", updated: "12 Dec", status: "In review" }], { actions: false, listTitle: "Department reports" }),
  "admin/users": make("Review user accounts and role assignment in the development interface.", [metric("Active accounts", "248", "Sample directory"), metric("Pending invites", "6", "Awaiting activation"), metric("Roles", "5", "Configured")],
    fields(["name", "Account"], ["email", "Email"], ["role", "Role"], ["status", "Status"]),
    [{ name: "Aarav Deshmukh", email: "aarav.deshmukh@college.edu", role: "Student", status: "Active" }, { name: "Dr. Meera Kulkarni", email: "meera.kulkarni@college.edu", role: "Mentor", status: "Active" }, { name: "Vikram Shah", email: "vikram.shah@college.edu", role: "Staff", status: "Pending" }], { addLabel: "Add user", addFields: [["name", "Full name"], ["email", "Email address"], ["role", "Role"]] }),
  "admin/students": make("Review the sample student directory and keep enrolment records organised.", [metric("Enrolled", "420", "Sample students"), metric("Active", "408", "Current term"), metric("Review needed", "12", "Sample records")],
    fields(["roll", "Roll No."], ["name", "Student"], ["program", "Program"], ["year", "Year"], ["status", "Status"]),
    [{ roll: "CS21001", name: "Aarav Deshmukh", program: "Computer Science", year: "3", status: "Active" }, { roll: "CS21002", name: "Sneha Kulkarni", program: "Computer Science", year: "3", status: "Active" }, { roll: "IT22014", name: "Riya Nair", program: "Information Technology", year: "2", status: "Review" }], { addLabel: "Add student", addFields: [["roll", "Roll number"], ["name", "Student name"], ["program", "Program"]] }),
  "admin/mentors": make("Review mentor accounts and their assigned student capacity.", [metric("Mentors", "26", "Sample directory"), metric("Mentees assigned", "396", "Across departments"), metric("Capacity alerts", "2", "Review assignments")],
    fields(["name", "Mentor"], ["department", "Department"], ["mentees", "Mentees"], ["status", "Status"]),
    [{ name: "Dr. Meera Kulkarni", department: "Computer Science", mentees: "26", status: "Active" }, { name: "Prof. Vikram Shah", department: "Computer Science", mentees: "24", status: "Active" }, { name: "Dr. Leena Rao", department: "Information Technology", mentees: "31", status: "Review" }], { addLabel: "Add mentor", addFields: [["name", "Mentor name"], ["department", "Department"]] }),
  "admin/staff": make("Review staff accounts and their current department assignments.", [metric("Staff accounts", "54", "Sample directory"), metric("Departments", "6", "Configured"), metric("Pending review", "3", "Sample assignments")],
    fields(["name", "Staff member"], ["department", "Department"], ["assignment", "Assignment"], ["status", "Status"]),
    [{ name: "Ananya Rao", department: "Computer Science", assignment: "Laboratory coordinator", status: "Active" }, { name: "Rohan Mehta", department: "Academic Office", assignment: "Examination support", status: "Active" }, { name: "Nisha Patil", department: "Information Technology", assignment: "Section administration", status: "Review" }], { addLabel: "Add staff account", addFields: [["name", "Staff name"], ["department", "Department"]] }),
  "admin/devices": make("Review attendance device inventory. No hardware connection is active in this frontend preview.", [metric("Registered devices", "8", "Sample inventory"), metric("Online", "7", "Sample status only"), metric("Needs service", "1", "Sample record")],
    fields(["device", "Device"], ["location", "Location"], ["lastSeen", "Last check-in"], ["status", "Status"]),
    [{ device: "CS-LAB-01", location: "Computer Lab 1", lastSeen: "Today · 09:14", status: "Online" }, { device: "CS-LAB-02", location: "Computer Lab 2", lastSeen: "Today · 09:08", status: "Online" }, { device: "MAIN-GATE-01", location: "Main Entrance", lastSeen: "Yesterday", status: "Service" }], { actions: false, listTitle: "Device inventory" }),
  "admin/settings": make("Review application preferences for this mock development environment.", [metric("Theme", "Available", "Light and dark"), metric("Session", "Browser", "Demo authentication"), metric("Backend", "Preview", "No settings saved")],
    fields(["setting", "Setting"], ["value", "Current value"], ["scope", "Scope"], ["status", "Status"]),
    [{ setting: "Appearance", value: "Light or dark", scope: "Browser", status: "Available" }, { setting: "Role navigation", value: "Enabled", scope: "Frontend", status: "Available" }, { setting: "Data persistence", value: "Local preview", scope: "Browser", status: "Demo only" }], { actions: false, listTitle: "Application settings" }),
  "admin/audit": make("Browse illustrative account and system events. This is not a production audit log.", [metric("Events today", "14", "Sample records"), metric("Sign-ins", "11", "Sample activity"), metric("Alerts", "1", "Requires review")],
    fields(["event", "Event"], ["actor", "Actor"], ["time", "Time"], ["status", "Result"]),
    [{ event: "Successful sign-in", actor: "admin@college.edu", time: "Today · 09:10", status: "Success" }, { event: "Role assignment updated", actor: "Academic Office", time: "Yesterday · 16:42", status: "Success" }, { event: "Unrecognised sign-in attempt", actor: "Preview account", time: "Yesterday · 08:04", status: "Review" }], { actions: false, listTitle: "Recent sample events" }),
};

const config = pages[`${role}/${page}`];
if (!config) {
  $("workspace-description").textContent = "There is no configured preview for this page.";
  throw new Error(`Missing workspace configuration: ${role}/${page}`);
}

$("workspace-description").textContent = config.description;
$("workspace-list-title").textContent = config.listTitle;
$("workspace-list-description").textContent = config.listDescription;
$("workspace-metrics").innerHTML = config.metrics.map((item) => `
  <article class="workspace-metric"><span class="workspace-metric-label">${escapeHtml(item.label)}</span><strong class="workspace-metric-value">${escapeHtml(item.value)}</strong><span class="workspace-metric-note">${escapeHtml(item.note)}</span></article>
`).join("");

const storageKey = `ms.preview.${role}.${page}`;
const saved = (() => {
  const raw = localStorage.getItem(storageKey);
  if (!raw) return null;
  try {
    return JSON.parse(raw);
  } catch (error) {
    console.error(`Invalid saved workspace data for ${role}/${page}:`, error);
    toast("Saved preview records could not be read; sample records are shown.", "error");
    return null;
  }
})();
let rows = Array.isArray(saved?.rows) ? saved.rows : config.rows.map((row, index) => ({ ...row, __id: `sample-${index}` }));
const state = saved?.state && typeof saved.state === "object" ? saved.state : {};
const statusColumn = config.columns.find((column) => column.key === "status");

function persist() {
  localStorage.setItem(storageKey, JSON.stringify({ rows, state }));
}

function statusTone(value) {
  const text = String(value || "").toLowerCase();
  if (/(active|good|ready|sent|recorded|success|on track|reviewed|improving)/.test(text)) return "ok";
  if (/(review|pending|draft|open|progress|service)/.test(text)) return "warn";
  if (/(blocked|failed|overdue|critical)/.test(text)) return "bad";
  return "";
}

function updateStatusOptions() {
  const select = $("workspace-status");
  if (!statusColumn) {
    select.closest("label").classList.add("d-none");
    return;
  }
  const values = [...new Set(rows.map((row) => row[statusColumn.key]).filter(Boolean))].sort();
  select.innerHTML = `<option value="">All statuses</option>${values.map((value) => `<option value="${escapeHtml(value)}">${escapeHtml(value)}</option>`).join("")}`;
}

function render() {
  const query = $("workspace-search").value.trim().toLowerCase();
  const statusFilter = $("workspace-status").value;
  const matching = rows.filter((row) =>
    (!statusFilter || row[statusColumn?.key] === statusFilter) &&
    (!query || config.columns.some((column) => String(row[column.key] ?? "").toLowerCase().includes(query)))
  );
  $("workspace-count").textContent = `${matching.length} of ${rows.length} records`;
  $("workspace-table-head").innerHTML = `<tr>${config.columns.map((column) => `<th scope="col">${escapeHtml(column.label)}</th>`).join("")}${config.actions ? "<th scope=\"col\">Action</th>" : ""}</tr>`;
  $("workspace-table-body").innerHTML = matching.map((row) => {
    const cells = config.columns.map((column) => {
      const value = row[column.key] ?? "—";
      if (column.key === "status") return `<td><span class="record-status ${statusTone(value)}">${escapeHtml(value)}</span></td>`;
      return `<td>${escapeHtml(value)}</td>`;
    }).join("");
    const action = config.actions ? `<td><button class="workspace-row-action" type="button" data-review-row="${escapeHtml(row.__id)}">${state[row.__id] ? "Reviewed" : "Mark reviewed"}</button></td>` : "";
    return `<tr>${cells}${action}</tr>`;
  }).join("");
  $("workspace-empty").classList.toggle("d-none", matching.length > 0);
  $("workspace-table-wrap").classList.toggle("d-none", matching.length === 0);
  $("workspace-table-body").querySelectorAll("[data-review-row]").forEach((button) => button.addEventListener("click", () => {
    state[button.dataset.reviewRow] = !state[button.dataset.reviewRow];
    persist();
    render();
  }));
}

function csvCell(value) {
  return `"${String(value ?? "").replace(/"/g, '""')}"`;
}

function exportCsv() {
  const output = [config.columns.map((column) => csvCell(column.label)).join(",")];
  rows.forEach((row) => output.push(config.columns.map((column) => csvCell(row[column.key])).join(",")));
  const url = URL.createObjectURL(new Blob([output.join("\r\n")], { type: "text/csv;charset=utf-8" }));
  const link = document.createElement("a");
  link.href = url;
  link.download = `${role}-${page}-preview.csv`;
  link.click();
  window.setTimeout(() => URL.revokeObjectURL(url), 0);
  toast("Sample records exported as CSV.", "success");
}

function openAddDialog() {
  const dialog = $("workspace-dialog");
  const form = $("workspace-form");
  if (!config.addFields.length) return;
  $("workspace-dialog-title").textContent = config.addLabel;
  form.innerHTML = config.addFields.map((field) => `
    <label>${escapeHtml(field[1])}<input class="form-control" name="${escapeHtml(field[0])}" ${field[0] === "due" ? 'type="date"' : field[0] === "email" ? 'type="email"' : "type=\"text\""} required maxlength="120"></label>
  `).join("") + `<div class="dialog-form-actions"><button class="btn btn-outline-secondary btn-sm" type="button" data-dialog-cancel>Cancel</button><button class="btn btn-primary btn-sm" type="submit">Save preview</button></div>`;
  form.querySelector("[data-dialog-cancel]").addEventListener("click", () => dialog.close());
  if (typeof dialog.showModal === "function") dialog.showModal();
  else toast("This browser does not support the preview dialog.", "error");
}

$("workspace-form").addEventListener("submit", (event) => {
  event.preventDefault();
  const form = event.currentTarget;
  if (!form.reportValidity()) return;
  const entry = Object.fromEntries(new FormData(form));
  const row = { __id: `added-${Date.now()}` };
  config.columns.forEach((column) => { row[column.key] = entry[column.key] || (column.key === "status" ? "Open" : "—"); });
  rows.unshift(row);
  persist();
  updateStatusOptions();
  render();
  $("workspace-dialog").close();
  toast("Preview record added in this browser.", "success");
});

$("workspace-search").addEventListener("input", render);
$("workspace-status").addEventListener("change", render);
$("workspace-export").addEventListener("click", exportCsv);
$("workspace-add").classList.toggle("d-none", !config.addFields.length);
$("workspace-add").querySelector("span").textContent = config.addLabel;
$("workspace-add").addEventListener("click", openAddDialog);
updateStatusOptions();
render();
