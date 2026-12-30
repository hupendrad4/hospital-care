// Switches act at once, and the page follows the hospital, without loading it anew.
// Without this file everything still works as plain forms.
const main = document.querySelector("main[data-live]");
let busy = false;
let drawn = "";
// The form keys differ on every load and mean no change.
const plain = (node) => node.innerHTML.replace(/(csrfmiddlewaretoken" value=")\w+/g, "$1");

function show(html, keep) {
  const next = new DOMParser().parseFromString(html, "text/html");
  const fresh = next.querySelector("main[data-live]");
  if (!fresh) return location.reload(); // signed out
  const text = plain(fresh);
  if (text === drawn) return; // a click under way must find its button
  drawn = text;
  main.replaceChildren(...fresh.childNodes);
  if (keep) document.getElementById(keep)?.focus();
}

async function load(url, options, keep) {
  const answer = await fetch(url, { credentials: "same-origin", ...options });
  if (!answer.ok) throw new Error(answer.status);
  show(await answer.text(), keep);
}

if (main) {
  drawn = plain(main);
  main.addEventListener("submit", async (event) => {
    const form = event.target;
    if (!form.matches("[data-now]")) return;
    event.preventDefault();
    if (busy) return;
    busy = true;
    main.setAttribute("aria-busy", "true");
    const button = event.submitter;
    try {
      await load(
        form.action,
        { method: "POST", body: new URLSearchParams(new FormData(form)) },
        button?.id,
      );
    } catch {
      const text = document.createElement("p");
      text.className = "note bad";
      text.setAttribute("role", "alert");
      text.textContent = "That was not saved. Check the connection and try again.";
      main.prepend(text);
    }
    busy = false;
    main.removeAttribute("aria-busy");
  });
  const follow = async () => {
    // A connection code or a message must stay until it is read.
    if (busy || document.hidden || main.querySelector("[data-keep]")) return;
    const focus = document.activeElement?.id;
    try {
      const answer = await fetch(location.href, { credentials: "same-origin" });
      if (answer.ok && !busy) show(await answer.text(), focus);
    } catch {
      /* next time */
    }
  };
  setInterval(follow, 5000);
  document.addEventListener("visibilitychange", follow);
}

document.addEventListener("click", async (event) => {
  const button = event.target.closest("[data-copy]");
  if (!button) return;
  await navigator.clipboard.writeText(
    document.getElementById(button.dataset.copy).textContent.trim(),
  );
  button.textContent = "Copied";
});
