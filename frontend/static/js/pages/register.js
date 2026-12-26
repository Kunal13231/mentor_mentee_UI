import { api, ApiError } from "../core/api.js";
import { endpoints } from "../core/endpoints.js";
import { setBusy } from "../core/ui.js";

const form = document.getElementById("register-form");
const message = document.getElementById("register-message");
const password = document.getElementById("register-password");

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  message.classList.add("d-none");
  if (!form.reportValidity()) return;
  if (password.value.length < 12) {
    password.setCustomValidity("Password must be at least 12 characters.");
    form.reportValidity();
    password.setCustomValidity("");
    return;
  }

  const button = document.getElementById("register-submit");
  setBusy(button, true, "Creating account");
  try {
    const result = await api.post(endpoints.register, {
      full_name: form.elements.full_name.value,
      email: form.elements.email.value,
      password: password.value,
    });
    sessionStorage.setItem("ms.verificationEmail", result.email);
    window.location.assign("/verify-email");
  } catch (error) {
    message.textContent = error instanceof ApiError ? error.message : "Registration failed. Please try again.";
    message.className = "alert alert-danger";
  } finally {
    setBusy(button, false);
  }
});
