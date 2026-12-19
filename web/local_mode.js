// Shown only when the page is served by local_app.py (single-user local install): a small note beside the chat
// buttons saying which model login the chat uses. On the shared server /api/local/status does not exist and nothing is added.
(function () {
  async function init() {
    const anchor = document.getElementById("crop-chat-toggle");
    if (!anchor) return;
    let s;
    try {
      const resp = await fetch("/api/local/status", { headers: { "Accept": "application/json" }, cache: "no-store" });
      if (!resp.ok) return;
      s = await resp.json();
    } catch (e) { return; }
    if (!s || s.mode !== "local") return;
    let note = document.getElementById("crop-local-mode");
    if (!note) {
      note = document.createElement("span");
      note.id = "crop-local-mode";
      const panel = document.getElementById("crop-chat-panel");   // end of the button row, after any plug-in button
      if (panel) panel.insertAdjacentElement("beforebegin", note); else anchor.insertAdjacentElement("afterend", note);
    }
    note.style.cssText = "margin-left:10px;font-size:.78rem;color:" + (s.ready ? "#3d6b4f" : "#b3261e");
    note.textContent = s.ready ? "Local · chat uses " + s.billing + (s.model ? " (" + s.model + ")" : "") : "Local · chat is off";
    note.title = s.ready ? "This page runs on your own machine. The chat is answered through " + s.billing + "." : s.message;
  }
  window.addEventListener("wxcrop:connections-changed", init);   // connections.js: a login was checked again
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", init); else init();
})();
