// Optional plug-in: switches features off when the account they need is not connected, and shows how to connect it.
// Backend: connections.py (GET /api/v1/connections) and, on a single-user local install, local_connections.py
// (save or remove a key). A key typed here goes to this machine only and is never shown again.
//
//   chat not connected       the chat box is switched off and says why
//   local install            a "Connections" button opens the panel: what is connected, what each connection switches on,
//                            the steps to get it, and a box for the key where there is one
//   shared server            no button; keys live in the server's .env
//
// Talks to the rest of the page through events only:
//   listens  wxcrop:connect             {id}  another script asks for the panel (crop.js: Light basemap chosen without a key)
//   sends    wxcrop:setup-available     the page may offer features that still need a key (local install)
//   sends    wxcrop:connections-changed {id, connected, features}  after a key was saved or removed or a check was repeated
// To remove the feature delete this file and its script tag.

(function () {
  const API = "/api/v1/connections";
  const LOCAL = "/api/local/connections/";
  let report = null;      // last answer of GET /api/v1/connections
  let isLocal = false;    // served by local_app.py: keys can be saved from the page
  let overlay = null;

  const el = (tag, attrs, ...kids) => {
    const n = document.createElement(tag);
    for (const [k, v] of Object.entries(attrs || {})) {
      if (k === "text") n.textContent = v; else if (k === "class") n.className = v; else n.setAttribute(k, v);
    }
    for (const k of kids) if (k) n.appendChild(typeof k === "string" ? document.createTextNode(k) : k);
    return n;
  };

  function injectCss() {
    if (document.getElementById("wxconn-css")) return;
    const css = `
      .wxconn-overlay{position:fixed;inset:0;background:rgba(15,30,45,.45);display:flex;align-items:center;justify-content:center;z-index:10000}
      .wxconn-card{background:#fff;color:#1a2b3c;width:min(680px,94vw);max-height:90vh;overflow:auto;border-radius:12px;padding:18px 20px;
        box-shadow:0 12px 40px rgba(0,0,0,.25);font-size:.88rem;line-height:1.45}
      .wxconn-card h3{margin:0 0 4px;font-size:1.05rem}
      .wxconn-lead{color:#44566a;margin:0 0 12px}
      .wxconn-private{display:flex;gap:10px;align-items:flex-start;background:#e8f6ee;border:1.5px solid #2e8b57;border-radius:10px;padding:10px 12px;margin:0 0 12px;color:#14532d}
      .wxconn-private .wxconn-lock{font-size:1.25rem;line-height:1.2}
      .wxconn-private b{display:block;font-size:.95rem;margin-bottom:2px}
      .wxconn-private span{font-size:.82rem}
      .wxconn-private-line{margin-top:6px;font-size:.78rem;font-weight:600;color:#1f6b3a}
      .wxconn-item{border:1px solid #d9e3ec;border-radius:10px;padding:12px 14px;margin:0 0 12px}
      .wxconn-item.focus{border-color:#0c7489;box-shadow:0 0 0 2px rgba(12,116,137,.18)}
      .wxconn-head{display:flex;align-items:center;gap:8px;flex-wrap:wrap}
      .wxconn-head b{font-size:.95rem}
      .wxconn-badge{font-size:.72rem;font-weight:700;border-radius:999px;padding:2px 9px}
      .wxconn-on{background:#e3f4e8;color:#1f6b3a}
      .wxconn-off{background:#fdecea;color:#a3271d}
      .wxconn-tag{font-size:.72rem;border-radius:999px;padding:2px 9px;background:#eef3f8;color:#44566a}
      .wxconn-line{margin:6px 0 0;color:#44566a;font-size:.82rem}
      .wxconn-line b{color:#1a2b3c}
      .wxconn-item ol{margin:6px 0 0;padding-left:20px;font-size:.82rem}
      .wxconn-item a{color:#0c7489}
      .wxconn-row{display:flex;gap:8px;align-items:center;flex-wrap:wrap;margin-top:10px}
      .wxconn-row input{flex:1;min-width:220px;border:1px solid #c7d3de;border-radius:8px;padding:7px 9px;font:inherit;font-family:ui-monospace,Menlo,Consolas,monospace;font-size:.8rem}
      .wxconn-card button{border:1px solid #d9e3ec;border-radius:8px;padding:6px 14px;background:#fff;cursor:pointer;font:inherit;font-weight:600}
      .wxconn-card button.primary{background:#0c7489;border-color:#0c7489;color:#fff}
      .wxconn-card button:disabled{opacity:.5;cursor:default}
      .wxconn-msg{min-height:1.1em;font-size:.8rem;margin-top:6px}
      .wxconn-msg.bad{color:#b3261e}.wxconn-msg.good{color:#1f6b3a}
      .wxconn-free{margin:0;padding-left:20px;font-size:.82rem;color:#44566a}
      .wxconn-actions{display:flex;justify-content:flex-end;margin-top:6px}
      #wxcrop-chat-off{padding:8px 12px;background:#fff6e5;border-bottom:1px solid #f0d9a8;color:#6b4e00;font-size:.82rem}
      #wxcrop-chat-off button{background:none;border:none;color:#0c7489;text-decoration:underline;cursor:pointer;padding:0;font:inherit;font-weight:600}`;
    document.head.appendChild(el("style", { id: "wxconn-css", text: css }));
  }

  async function load(fresh) {
    const resp = await fetch(API + (fresh ? "?fresh=true" : ""), { headers: { "Accept": "application/json" }, cache: "no-store" });
    if (!resp.ok) throw new Error("HTTP " + resp.status);
    report = await resp.json();
    return report;
  }
  const byId = id => ((report && report.connections) || []).find(c => c.id === id) || null;
  const missing = () => ((report && report.connections) || []).filter(c => !c.connected).length;

  function announce(id) {
    const c = byId(id);
    window.dispatchEvent(new CustomEvent("wxcrop:connections-changed", { detail: { id, connected: !!(c && c.connected), features: (report && report.features) || {} } }));
  }

  // ── Feature switches the plug-in owns ─────────────────────────────────────────────────────────────────────────────
  function applyChatGate() {
    const on = !report || !report.features || report.features.chat !== false;
    const input = document.getElementById("crop-chat-input");
    const panel = document.getElementById("crop-chat-panel");
    if (input) {
      if (!input.dataset.placeholderOn) input.dataset.placeholderOn = input.placeholder;
      input.disabled = !on;
      input.placeholder = on ? input.dataset.placeholderOn : "The chat is switched off: no model is connected.";
    }
    let note = document.getElementById("wxcrop-chat-off");
    if (on) { if (note) note.remove(); return; }
    if (!panel) return;
    if (!note) { note = el("div", { id: "wxcrop-chat-off" }); panel.insertBefore(note, panel.firstChild); }
    note.textContent = "The chat is switched off because no model is connected. The maps and loss layers work without it. ";
    if (isLocal) {
      const link = el("button", { type: "button", text: "Show me how to switch it on" });
      link.addEventListener("click", () => openPanel("chat_model"));
      note.appendChild(link);
    }
  }

  function syncButton() {
    const btn = document.getElementById("wxcrop-connections-btn");
    if (!btn) return;
    const n = missing();
    btn.textContent = n ? "🔌 Connections · " + n + " to set up" : "🔌 Connections";
  }

  // ── Panel ─────────────────────────────────────────────────────────────────────────────────────────────────────────
  async function send(method, id, body) {
    const resp = await fetch(LOCAL + encodeURIComponent(id), { method, headers: { "Content-Type": "application/json", "Accept": "application/json" },
      body: body ? JSON.stringify(body) : undefined });
    let data = {};
    try { data = await resp.json(); } catch (e) {}
    if (!resp.ok) {
      const d = data.detail;
      const err = new Error(typeof d === "string" ? d : (d && d.message) || "The request was not accepted (HTTP " + resp.status + ").");
      err.rejected = !!(d && d.rejected);
      throw err;
    }
    if (data.report) report = data.report;
    return data;
  }

  function renderItem(c, focusId) {
    const item = el("div", { class: "wxconn-item" + (c.id === focusId ? " focus" : ""), "data-id": c.id });
    item.appendChild(el("div", { class: "wxconn-head" }, el("b", { text: c.title }),
      el("span", { class: "wxconn-badge " + (c.connected ? "wxconn-on" : "wxconn-off"), text: c.connected ? "Connected" : "Not connected" }),
      el("span", { class: "wxconn-tag", text: c.free ? "Free" : "Subscription or paid key" })));
    item.appendChild(el("div", { class: "wxconn-line" }, el("b", { text: "Switches on: " }), c.unlocks));
    item.appendChild(el("div", { class: "wxconn-line" }, el("b", { text: "Cost: " }), c.cost));
    if (c.method) item.appendChild(el("div", { class: "wxconn-line" }, el("b", { text: "This install uses: " }), c.method));
    if (c.detail && (c.id === "chat_model" || !c.connected)) item.appendChild(el("div", { class: "wxconn-line" }, el("b", { text: "Now: " }), c.detail));

    const msg = el("div", { class: "wxconn-msg" });
    const say = (text, kind) => { msg.textContent = text || ""; msg.className = "wxconn-msg" + (kind ? " " + kind : ""); };

    if (!c.connected && (c.steps || []).length) {
      const ol = el("ol");
      c.steps.forEach(s => ol.appendChild(el("li", { text: s })));
      item.appendChild(ol);
      if (c.url) item.appendChild(el("div", { class: "wxconn-line" }, el("a", { href: c.url, target: "_blank", rel: "noopener noreferrer", text: c.url.replace(/^https?:\/\//, "") + " ↗" })));
      if (c.alternative) item.appendChild(el("div", { class: "wxconn-line", text: c.alternative }));
    }

    if (c.id === "chat_model") {
      const again = el("button", { type: "button", text: "Check again" });
      again.addEventListener("click", async () => {
        again.disabled = true; say("Checking…");
        try { await load(true); refresh("chat_model"); announce("chat_model"); } catch (e) { say("Could not check: " + e.message, "bad"); again.disabled = false; }
      });
      item.appendChild(el("div", { class: "wxconn-row" }, again));
    } else if (isLocal && (c.fields || []).length) {
      if (c.connected) {
        const remove = el("button", { type: "button", text: "Remove key" });
        remove.addEventListener("click", async () => {
          remove.disabled = true; say("");
          try { await send("DELETE", c.id); refresh(c.id); announce(c.id); } catch (e) { say("Not removed: " + e.message, "bad"); remove.disabled = false; }
        });
        item.appendChild(el("div", { class: "wxconn-row" }, el("span", { class: "wxconn-line", text: "The key is saved in the .env file of this install." }), remove));
      } else {
        const inputs = c.fields.map(f => el("input", { type: "password", autocomplete: "off", spellcheck: "false", placeholder: f.label, "aria-label": f.label, "data-env": f.env }));
        const save = el("button", { type: "button", class: "primary", text: "Save" });
        let force = false;
        const submit = async () => {
          const values = {};
          inputs.forEach(i => { values[i.dataset.env] = i.value.trim(); });
          if (Object.values(values).some(v => !v)) { say("Paste the key first.", "bad"); return; }
          save.disabled = true; say("Checking the key…");
          try {
            const out = await send("POST", c.id, { values, force });
            refresh(c.id, out.message, out.check === "ok" ? "good" : "");
            announce(c.id);
          } catch (e) {
            save.disabled = false;
            if (e.rejected) { force = true; save.textContent = "Save anyway"; say(e.message + " If the key is locked to a website it can still work in the browser: press Save anyway.", "bad"); }
            else say("Not saved: " + e.message, "bad");
          }
        };
        save.addEventListener("click", submit);
        inputs.forEach(i => { i.addEventListener("keydown", e => { if (e.key === "Enter") submit(); }); i.addEventListener("input", () => { force = false; save.textContent = "Save"; }); });
        item.appendChild(el("div", { class: "wxconn-row" }, ...inputs, save));
        item.appendChild(el("div", { class: "wxconn-private-line", text: "🔒 Saved on this computer only. We promise not to forward it to any WxCrop server." }));
      }
    } else if (!c.connected && (c.fields || []).length) {
      item.appendChild(el("div", { class: "wxconn-line", text: "On this server the key is set in the .env file as " + c.fields.map(f => f.env).join(", ") + "." }));
    }
    item.appendChild(msg);
    item._say = say;
    return item;
  }

  function refresh(focusId, message, kind) {
    applyChatGate(); syncButton();
    if (!overlay) return;
    const card = overlay.firstChild;
    card.textContent = "";
    card.appendChild(el("h3", { text: "Connections" }));
    card.appendChild(el("p", { class: "wxconn-lead", text: "WxCrop runs on public data. Only the features below need an account of your own. A feature without its account is switched off and everything else keeps working." }));
    if (isLocal) {   // keys are typed only on a local install; say plainly where they go
      card.appendChild(el("div", { class: "wxconn-private", role: "note" },
        el("span", { class: "wxconn-lock", text: "🔒" }),
        el("div", null,
          el("b", { text: "You are on localhost, not on the internet. What you enter here stays on this computer." }),
          el("span", { text: "This page is served by a program on your own computer (address " + location.host + "), not by a website. A key you enter is saved only on this computer, in the .env file of this install. We promise that it is never forwarded to the WxCrop team or to any WxCrop server. It goes only to the service that issued it (for example CARTO), to check it and to load its map tiles."
            + (/codex/i.test((byId("chat_model") || {}).method || "") ? " Your ChatGPT sign-in is handled by the Codex CLI on this computer; WxCrop never sees your password." : "") }))));
    }
    ((report && report.connections) || []).forEach(c => {
      const item = renderItem(c, focusId);
      card.appendChild(item);
      if (c.id === focusId && message) item._say(message, kind);
    });
    const free = el("div", { class: "wxconn-item" }, el("div", { class: "wxconn-head" }, el("b", { text: "No account needed" }), el("span", { class: "wxconn-badge wxconn-on", text: "Always on" })));
    const ul = el("ul", { class: "wxconn-free" });
    ((report && report.no_account_needed) || []).forEach(t => ul.appendChild(el("li", { text: t })));
    free.appendChild(ul);
    card.appendChild(free);
    const close = el("button", { type: "button", text: "Close" });
    close.addEventListener("click", closePanel);
    card.appendChild(el("div", { class: "wxconn-actions" }, close));
    const target = focusId && card.querySelector('.wxconn-item[data-id="' + focusId + '"]');
    if (target) { target.scrollIntoView({ block: "nearest" }); const input = target.querySelector("input"); if (input) input.focus(); }
  }

  function closePanel() { if (overlay) { overlay.remove(); overlay = null; } }

  async function openPanel(focusId) {
    injectCss();
    if (!overlay) {
      overlay = el("div", { class: "wxconn-overlay", role: "dialog", "aria-modal": "true", "aria-label": "Connections" }, el("div", { class: "wxconn-card" }));
      overlay.addEventListener("click", e => { if (e.target === overlay) closePanel(); });
      document.body.appendChild(overlay);
    }
    refresh(focusId);
    try { await load(true); refresh(focusId); } catch (e) {}
  }
  document.addEventListener("keydown", e => { if (e.key === "Escape") closePanel(); });

  async function init() {
    try { await load(false); } catch (e) { return; }   // plug-in backend absent: change nothing
    try { const s = await fetch("/api/local/status", { headers: { "Accept": "application/json" } }); isLocal = s.ok && (await s.json()).mode === "local"; } catch (e) { isLocal = false; }
    injectCss();
    applyChatGate();
    if (!isLocal) return;
    window.WxCropSetup = Object.assign(window.WxCropSetup || {}, { carto: true });
    window.dispatchEvent(new CustomEvent("wxcrop:setup-available"));
    window.addEventListener("wxcrop:connect", e => openPanel(e.detail && e.detail.id));
    const panel = document.getElementById("crop-chat-panel");
    if (panel && !document.getElementById("wxcrop-connections-btn")) {
      const btn = el("button", { id: "wxcrop-connections-btn", type: "button", class: "chat-export-btn",
        title: "The accounts this install can use (chat model, Light basemap), what each one switches on and how to connect it." });
      panel.insertAdjacentElement("beforebegin", btn);
      btn.addEventListener("click", () => openPanel());
      syncButton();
    }
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", init); else init();
})();
