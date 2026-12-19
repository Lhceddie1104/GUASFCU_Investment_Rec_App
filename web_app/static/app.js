// While a form is being sent, show that it is working and stop a second click.
document.querySelectorAll("form[data-busy]").forEach((form) => {
  const button = form.querySelector("button");
  const label = button.textContent;
  form.addEventListener("submit", () => {
    button.disabled = true;
    button.textContent = form.dataset.busy;
  });
  // Coming back with the browser's Back button restores the page as it was, so reset the button.
  window.addEventListener("pageshow", () => {
    button.disabled = false;
    button.textContent = label;
  });
});
