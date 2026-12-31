import { api, ApiError } from "../core/api.js";
import { endpoints } from "../core/endpoints.js";
import { setBusy } from "../core/ui.js";

const form = document.getElementById("verification-form");
const message = document.getElementById("verification-message");
const email = document.getElementById("verification-email");
const code = document.getElementById("verification-code");
const loginLink = document.getElementById("verification-login");
const setupForm = document.getElementById("password-setup-form");
let setupToken = null;
const emailFromRegistration = sessionStorage.getItem("ms.verificationEmail");
const enrollmentFromRegistration = sessionStorage.getItem("ms.verificationEnrollment");

if (emailFromRegistration) {
  email.value = emailFromRegistration;
  sessionStorage.removeItem("ms.verificationEmail");
}
if (enrollmentFromRegistration) {
  document.getElementById("verification-enrollment").textContent = enrollmentFromRegistration;
  sessionStorage.removeItem("ms.verificationEnrollment");
}

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  message.classList.add("d-none");
  if (!form.reportValidity()) return;

  const button = document.getElementById("verify-email-submit");
  setBusy(button, true, "Verifying code");
  try {
    const result = await api.post(endpoints.verifyEmail, {
      email: email.value,
      code: code.value,
    });
    setupToken = result.setup_token;
    message.textContent = result.message;
    message.className = "alert alert-success";
    form.classList.add("d-none");
    setupForm.classList.remove("d-none");
  } catch (error) {
    message.textContent = error instanceof ApiError ? error.message : "Email verification failed.";
    message.className = "alert alert-danger";
  } finally {
    setBusy(button, false);
  }
});

setupForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  message.classList.add("d-none");
  if (!setupForm.reportValidity()) return;
  const password = document.getElementById("setup-password");
  const confirmPassword = document.getElementById("setup-password-confirm");
  if (password.value !== confirmPassword.value) {
    message.textContent = "The passwords do not match.";
    message.className = "alert alert-danger";
    return;
  }

  const button = document.getElementById("password-setup-submit");
  setBusy(button, true, "Setting password");
  try {
    const result = await api.post(endpoints.completeRegistration, {
      setup_token: setupToken,
      password: password.value,
    });
    setupForm.classList.add("d-none");
    loginLink.classList.remove("d-none");
    message.textContent = result.message;
    message.className = "alert alert-success";
  } catch (error) {
    message.textContent = error instanceof ApiError ? error.message : "Could not set the password.";
    message.className = "alert alert-danger";
  } finally {
    setBusy(button, false);
  }
});

document.getElementById("resend-verification-submit").addEventListener("click", async (event) => {
  message.classList.add("d-none");
  if (!email.reportValidity()) return;

  const button = event.currentTarget;
  setBusy(button, true, "Sending code");
  try {
    const result = await api.post(endpoints.resendVerification, { email: email.value });
    message.textContent = result.message;
    message.className = "alert alert-info";
  } catch (error) {
    message.textContent = error instanceof ApiError ? error.message : "Could not send a new code.";
    message.className = "alert alert-danger";
  } finally {
    setBusy(button, false);
  }
});
