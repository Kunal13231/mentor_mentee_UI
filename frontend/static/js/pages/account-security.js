import { api, session } from "../core/api.js";
import { endpoints } from "../core/endpoints.js";
import { setBusy } from "../core/ui.js";

const form = document.getElementById("password-change-form");
const message = document.getElementById("password-change-message");
const newPassword = document.getElementById("new-password");
const confirmPassword = document.getElementById("confirm-password");

function showMessage(text, isError) {
  message.textContent = text;
  message.className = isError ? "alert alert-danger" : "alert alert-success";
}

confirmPassword.addEventListener("input", () => {
  confirmPassword.setCustomValidity(
    confirmPassword.value === newPassword.value ? "" : "Passwords do not match."
  );
});
newPassword.addEventListener("input", () => {
  confirmPassword.setCustomValidity(
    confirmPassword.value === newPassword.value ? "" : "Passwords do not match."
  );
});

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  message.classList.add("d-none");
  if (!form.reportValidity()) return;

  const button = document.getElementById("password-change-submit");
  setBusy(button, true, "Updating password");
  try {
    await api.post(endpoints.changePassword, {
      current_password: document.getElementById("current-password").value,
      new_password: newPassword.value,
    });
    form.reset();
    showMessage("Password updated. Sign in again with your new password.", false);
    session.clear();
    window.setTimeout(() => window.location.assign("/login"), 1200);
  } catch (error) {
    showMessage(error.message, true);
    setBusy(button, false);
  }
});
