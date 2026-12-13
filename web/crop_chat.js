// Crop Viewer chat assistant — answers questions about FSAID crops and derived screening layers
// and can drive the map (zoom to county, change color mode, set date).
// Backend: POST /api/v1/crop/chat -> {reply, actions}. Reuses .hw-chat-* CSS classes.

(function () {
  let convo = null;   // per-tab conversation store handle (chat_convos.js); .messages() is the live history
  const WELCOME = "Hi! I can answer questions about crops, weather and hazard risk for the area on this map, and control the map. Florida is the current demo region. Try: **\"How much citrus is in Okeechobee County in 2024?\"**, **\"Top crops by acreage statewide\"**, or **\"Zoom to Hendry County\"**.";

  // ── Export the conversation (welcome + all turns) as a self-contained HTML doc, or to PDF via print ──
  function escHtml(s) {
    return String(s).replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
  }
  function buildHtml() {
    const turns = [{ role: "assistant", content: WELCOME }, ...(convo ? convo.messages() : [])];
    const body = turns.map(m => {
      const who = m.role === "user" ? "You" : "Assistant";
      const inner = m.role === "user" ? "<p>" + escHtml(m.content) + "</p>" : renderMarkdown(m.content);
      return `<div class="msg ${m.role}"><div class="who">${who}</div>${inner}</div>`;
    }).join("\n");
    return `<!doctype html><html><head><meta charset="utf-8"><title>Florida Crop Viewer — chat</title><style>
      body{font-family:-apple-system,Segoe UI,Roboto,Arial,sans-serif;max-width:820px;margin:24px auto;padding:0 16px;color:#1a2b3c}
      h1{font-size:18px;margin:0 0 2px} .ts{color:#888;font-size:12px;margin-bottom:16px}
      .msg{margin:10px 0;padding:10px 14px;border-radius:10px;font-size:14px;line-height:1.5;max-width:85%}
      .who{font-size:11px;font-weight:700;color:#8a97a4;margin-bottom:4px}
      .user{background:#0c7489;color:#fff;margin-left:auto} .user .who{color:#d8eef3}
      .assistant{background:#f5f8fa;border:1px solid #e2e8ee}
      table{border-collapse:collapse;font-size:13px;margin:6px 0;width:100%}
      th,td{border:1px solid #d0dde8;padding:4px 8px;text-align:left} th{background:#eef4fa}
      p{margin:3px 0} @media print{.msg{break-inside:avoid}}
    </style></head><body>
      <h1>Florida Crop Viewer — chat transcript</h1>
      <div class="ts">Exported ${escHtml(new Date().toLocaleString())}</div>
      ${body}
    </body></html>`;
  }
  function exportHtml() {
    const blob = new Blob([buildHtml()], { type: "text/html;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    const ts = new Date().toISOString().slice(0, 16).replace(/[-:T]/g, "");
    a.href = url; a.download = "crop-chat-" + ts + ".html";
    document.body.appendChild(a); a.click(); a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }
  function exportPdf() {
    const w = window.open("", "_blank");
    if (!w) { alert("Popup blocked — allow popups for this site to save PDF, or use the HTML button."); return; }
    w.document.write(buildHtml());
    w.document.close(); w.focus();
    setTimeout(() => w.print(), 350);   // browser print dialog -> "Save as PDF"
  }

  function executeActions(actions) {
    if (!actions || !window.CropMap) return;
    for (const a of actions) {
      if (a.type === "zoom") window.CropMap.zoomTo(a.lat, a.lon, a.zoom);
      else if (a.type === "set_date") window.CropMap.setDate(a.date);
    }
  }

  // ── Markdown (bold + tables), mirrors hurricane_chat.js ──────────────────────
  function renderMarkdown(text) {
    text = escHtml(text).replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>");   // the text is escaped first: only the markup built here is HTML
    const lines = text.split("\n");
    let html = "", inTable = false, rows = [];
    for (const line of lines) {
      if (line.trim().startsWith("|")) {
        if (!inTable) { inTable = true; rows = []; }
        rows.push(line.trim());
      } else {
        if (inTable) { html += renderTable(rows); rows = []; inTable = false; }
        html += line ? `<p>${line}</p>` : "";
      }
    }
    if (inTable) html += renderTable(rows);
    return html;
  }
  function renderTable(rows) {
    if (rows.length < 2) return rows.join("<br>");
    const header = rows[0].split("|").filter(c => c.trim()).map(c => `<th>${c.trim()}</th>`).join("");
    const body = rows.slice(2).map(r =>
      `<tr>${r.split("|").filter(c => c.trim()).map(c => `<td>${c.trim()}</td>`).join("")}</tr>`).join("");
    return `<table class="hw-chat-table"><thead><tr>${header}</tr></thead><tbody>${body}</tbody></table>`;
  }

  function addMessage(role, content) {
    const log = document.getElementById("crop-chat-log");
    if (!log) return;
    const div = document.createElement("div");
    div.className = `hw-chat-msg hw-chat-${role}`;
    if (role === "assistant") div.innerHTML = renderMarkdown(content);
    else div.textContent = content;
    log.appendChild(div);
    log.scrollTop = log.scrollHeight;
  }
  function addTyping() {
    const log = document.getElementById("crop-chat-log");
    if (!log) return;
    const div = document.createElement("div");
    div.className = "hw-chat-msg hw-chat-assistant hw-chat-typing";
    div.id = "crop-chat-typing";
    div.innerHTML = "<span></span><span></span><span></span>";
    log.appendChild(div);
    log.scrollTop = log.scrollHeight;
  }
  function removeTyping() {
    const el = document.getElementById("crop-chat-typing");
    if (el) el.remove();
  }

  async function requestCropChat(payload) {
    // A gateway timeout does not prove that the model stopped. Never replay a
    // potentially billable request automatically. Cold weather reads can take minutes.
    {
      const controller = new AbortController();
      const timeout = window.setTimeout(() => controller.abort(), 600000);
      let resp;
      try {
        resp = await fetch("/api/v1/crop/chat", {
          method: "POST",
          headers: {
            "Accept": "application/json",
            "Content-Type": "application/json",
          },
          body: JSON.stringify(payload),
          signal: controller.signal,
        });
      } catch (error) {
        if (error?.name === "AbortError") {
          throw new Error("Request timed out after 10 minutes. The server may still be working; do not immediately resend.");
        }
        throw error;
      } finally {
        window.clearTimeout(timeout);
      }
      const raw = await resp.text();
      let data;
      try {
        data = JSON.parse(raw);
      } catch (_parseError) {
        const description = /^\s*</.test(raw) ? "an HTML error page" : "a non-JSON response";
        throw new Error(`HTTP ${resp.status}: server returned ${description}. Please retry.`);
      }
      if (!resp.ok) {
        const detail = data.detail || data.error || resp.statusText || "request failed";
        throw new Error(`HTTP ${resp.status}: ${detail}`);
      }
      return data;
    }
  }

  // Conversations with a request in flight. A reply is stored in the conversation it was asked in, even if the user clicked New or
  // switched chats meanwhile; the send button only blocks the conversation that is waiting.
  const pending = new Set();
  function syncSend() {
    const btn = document.getElementById("crop-chat-send");
    if (btn && convo) btn.disabled = pending.has(convo.activeId());
  }

  async function sendMessage() {
    const input = document.getElementById("crop-chat-input");
    const text = input?.value.trim();
    if (!text) return;
    const cid = convo.activeId();
    if (pending.has(cid)) return;
    input.value = "";
    pending.add(cid); syncSend();

    convo.append({ role: "user", content: text }, cid);
    addMessage("user", text);
    addTyping();

    const map_state = window.CropMap ? window.CropMap.getState() : null;
    try {
      const data = await requestCropChat({ messages: convo.messagesOf(cid), map_state });
      const here = convo.activeId() === cid;
      if (here) removeTyping();
      if (data.error) {
        if (here) addMessage("assistant", "Error: " + data.error);
      } else {
        convo.append({ role: "assistant", content: data.reply }, cid);
        if (here) addMessage("assistant", data.reply);
        executeActions(data.actions || []);
      }
    } catch (e) {
      if (convo.activeId() === cid) { removeTyping(); addMessage("assistant", "Request failed: " + e.message); }
    } finally {
      pending.delete(cid); syncSend();
      if (convo.activeId() === cid) input.focus();
    }
  }

  // Re-render the chat log from a conversation's stored messages (called on init + on switch/new/delete).
  function renderLog(messages) {
    const log = document.getElementById("crop-chat-log");
    if (!log) return;
    log.innerHTML = "";
    if (!messages || !messages.length) addMessage("assistant", WELCOME);   // welcome is not stored
    else messages.forEach(m => addMessage(m.role, m.content));
    if (convo && pending.has(convo.activeId())) addTyping();               // switched back to a chat that is still waiting
    syncSend();
  }

  function initChat() {
    const toggle = document.getElementById("crop-chat-toggle");
    const panel = document.getElementById("crop-chat-panel");
    const send = document.getElementById("crop-chat-send");
    const input = document.getElementById("crop-chat-input");
    if (!toggle) return;

    toggle.addEventListener("click", () => {
      panel.classList.toggle("open");
      toggle.textContent = panel.classList.contains("open") ? "✕ Close Chat" : "💬 Ask AI";
    });
    send?.addEventListener("click", sendMessage);
    input?.addEventListener("keydown", e => {
      if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); sendMessage(); }
    });
    document.getElementById("crop-chat-html")?.addEventListener("click", exportHtml);
    document.getElementById("crop-chat-pdf")?.addEventListener("click", exportPdf);

    // Bind the per-tab conversation store; onLoad re-renders the log when a conversation is switched.
    convo = window.ChatConvos.init({
      mode: "crop",
      panelEl: document.querySelector('.conv-panel[data-mode="crop"]'),
      onLoad: renderLog,
      onNew: () => {   // New chat: make sure the chat panel is open and ready to type
        if (panel && !panel.classList.contains("open")) { panel.classList.add("open"); if (toggle) toggle.textContent = "✕ Close Chat"; }
        input?.focus();
      },
    });
    renderLog(convo.messages());
    // Read-only view of the active conversation for optional plug-ins (crop_chat_share.js).
    window.CropChat = { messages: () => convo.messages().slice(), conversationId: () => convo.activeId() };
  }

  document.addEventListener("DOMContentLoaded", initChat);
})();
