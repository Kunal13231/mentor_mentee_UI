const form = document.getElementById("account-help-form");
const message = document.getElementById("account-help-message");

form.addEventListener("submit", (event) => {
  event.preventDefault();
  if (!form.reportValidity()) return;
  message.textContent = "Password recovery is not connected in this preview. Please contact your college administrator for help.";
  message.classList.remove("d-none");
});
