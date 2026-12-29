// Sends a photo as soon as it's picked. Without this script the page shows a button instead.
// The size check here only saves someone a long wait: the server checks again.
for (const form of document.querySelectorAll("form[data-max-bytes]")) {
  form.addEventListener("change", (event) => {
    const file = event.target.files && event.target.files[0];
    if (!file) return;
    const slot = form.closest(".slot");
    const problem = slot.querySelector(".problem");
    if (file.size > Number(form.dataset.maxBytes)) {
      problem.textContent = form.dataset.tooBig;
      problem.hidden = false;
      event.target.value = "";
      return;
    }
    problem.hidden = true;
    slot.querySelector(".sending").hidden = false;
    form.submit();
    form.hidden = true;
  });
}

// The phone's back button can bring the page back as it was, in the middle of sending.
window.addEventListener("pageshow", (event) => {
  if (event.persisted) window.location.reload();
});
