import { api, ApiError } from "../core/api.js";
import { endpoints } from "../core/endpoints.js";
import { setBusy } from "../core/ui.js";

const form = document.getElementById("register-form");
const message = document.getElementById("register-message");
const enrollmentNumber = document.getElementById("enrollment-number");
const fullName = document.getElementById("full-name");
const enrollmentHint = document.getElementById("enrollment-hint");
let lookupSequence = 0;

async function lookupEnrollment() {
  const enrollment = enrollmentNumber.value.trim();
  const sequence = ++lookupSequence;
  fullName.value = "";
  enrollmentHint.textContent = "Checking enrollment number…";
  if (!enrollment) {
    enrollmentHint.textContent = "Your registered student name will appear here.";
    return false;
  }
  try {
    const student = await api.get(endpoints.enrollmentLookup(enrollment));
    if (sequence !== lookupSequence) return false;
    enrollmentNumber.value = student.enrollment_number;
    fullName.value = student.full_name;
    enrollmentHint.textContent = "Enrollment number verified.";
    enrollmentHint.className = "form-text text-success";
    return true;
  } catch (error) {
    if (sequence === lookupSequence) {
      enrollmentHint.textContent = error.message;
      enrollmentHint.className = "form-text text-danger";
    }
    return false;
  }
}

enrollmentNumber.addEventListener("change", lookupEnrollment);
enrollmentNumber.addEventListener("blur", () => {
  if (enrollmentNumber.value.trim() && !fullName.value) lookupEnrollment();
});

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  message.classList.add("d-none");
  if (!form.reportValidity()) return;
  if (!fullName.value && !(await lookupEnrollment())) return;

  const button = document.getElementById("register-submit");
  setBusy(button, true, "Creating account");
  try {
    const result = await api.post(endpoints.register, {
      enrollment_number: enrollmentNumber.value,
      email: form.elements.email.value,
    });
    sessionStorage.setItem("ms.verificationEmail", result.email);
    sessionStorage.setItem("ms.verificationEnrollment", result.enrollment_number);
    window.location.assign("/verify-email");
  } catch (error) {
    message.textContent = error instanceof ApiError ? error.message : "Registration failed. Please try again.";
    message.className = "alert alert-danger";
  } finally {
    setBusy(button, false);
  }
});
