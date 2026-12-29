// The candidate cards work without this. When a filter changes, HTMX swaps the whole list, which
// would close every More information. This opens the same ones again, with the new values in them.

let open = [];

document.addEventListener("htmx:beforeSwap", () => {
  open = Array.from(document.querySelectorAll(".candidate-cards details[open]"), (d) => d.id);
});

document.addEventListener("htmx:afterSwap", () => {
  for (const id of open) {
    document.getElementById(id)?.setAttribute("open", "");
  }
});
