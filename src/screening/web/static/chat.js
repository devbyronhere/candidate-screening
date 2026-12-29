// The demo web chat. The server renders and escapes every message; this only sends what's typed or
// tapped, and swaps in the server's messages when they change.

// One start per page: a double click mustn't make two candidates.
for (const form of document.querySelectorAll("form[data-once]")) {
  form.addEventListener("submit", () => {
    form.querySelector("button").disabled = true;
  });
  // The back button can bring the page back as it was, with the button still off.
  window.addEventListener("pageshow", () => {
    form.querySelector("button").disabled = false;
  });
}

const chat = document.querySelector(".chat");
if (chat) {
  const thread = chat.querySelector(".chat-thread");
  const problem = chat.querySelector(".chat-problem");
  const form = chat.querySelector(".chat-composer");
  const input = form.elements.text;
  let shown = null;
  let sending = false;
  let latest = 0; // answers can arrive out of order: only the newest request counts
  let unsent = null; // the last message that didn't get through, and its key

  let following = true; // reading the newest message, not scrolled up to an older one

  let lastTop = 0;

  const toBottom = () => {
    thread.scrollTop = thread.scrollHeight;
  };
  // Only moving up stops the following: a message or a resize that leaves the thread short of the
  // bottom isn't the person reading back.
  thread.addEventListener("scroll", () => {
    const left = thread.scrollHeight - thread.scrollTop - thread.clientHeight;
    if (left < 80) following = true;
    else if (thread.scrollTop < lastTop) following = false;
    lastTop = thread.scrollTop;
  });
  // Opening the test clock panel makes the chat shorter: keep the newest message in sight.
  new ResizeObserver(() => {
    if (following) toBottom();
  }).observe(thread);

  const show = (html, jump) => {
    if (html === shown) return;
    const follow = jump || following;
    shown = html;
    thread.innerHTML = html;
    if (follow) {
      following = true;
      toBottom();
    }
  };

  const fail = (text) => {
    problem.textContent = text;
    problem.hidden = !text;
  };

  const ask = async (options) => {
    const mine = ++latest;
    const response = await fetch(chat.dataset.url, options);
    if (response.redirected || response.status === 401 || response.status === 403) {
      window.location.reload(); // logged out, or an old session
      return null;
    }
    return { response, html: await response.text(), newest: mine === latest };
  };

  // A new key for each message, and the same one when that message is tried again, so the server
  // stores it once.
  const keyFor = (text, button) => {
    if (unsent && unsent.text === text && unsent.button === button) return unsent.key;
    const bytes = crypto.getRandomValues(new Uint8Array(16));
    return Array.from(bytes, (b) => b.toString(16).padStart(2, "0")).join("");
  };

  const send = async (text, button) => {
    if (sending || (!button && !text.trim())) return;
    sending = true;
    for (const b of thread.querySelectorAll("button")) b.disabled = true;
    unsent = { text, button, key: keyFor(text, button) };
    try {
      const answer = await ask({
        method: "POST",
        headers: { "X-CSRF-Token": chat.dataset.csrf },
        body: new URLSearchParams({ text, button, message_key: unsent.key }),
      });
      if (!answer) return;
      if (!answer.response.ok) {
        fail(answer.html);
        return;
      }
      unsent = null;
      fail("");
      if (!button && input.value === text) input.value = "";
      show(answer.html, true);
    } catch {
      fail("Not sent. Check your connection and try again.");
    } finally {
      sending = false;
      for (const b of thread.querySelectorAll("button")) b.disabled = false;
      input.focus();
    }
  };

  const poll = async () => {
    if (sending || document.hidden) return;
    try {
      const answer = await ask();
      if (answer && answer.response.ok && answer.newest) show(answer.html, false);
    } catch {
      // Offline for a moment: the next look tries again.
    }
  };

  const loop = async () => {
    await poll();
    setTimeout(loop, Number(chat.dataset.pollMs));
  };

  form.addEventListener("submit", (event) => {
    event.preventDefault();
    send(input.value, "");
  });
  thread.addEventListener("click", (event) => {
    const button = event.target.closest("[data-button]");
    if (button) send("", button.dataset.button);
  });
  document.addEventListener("visibilitychange", poll);
  form.hidden = false; // it can't send without this script, so the page hides it until now
  input.focus();
  toBottom();
  loop();
}
