// Per-tab client-side conversation store for the Crop & Hurricane chats.
// Each mode keeps its OWN list of conversations in localStorage (survives refresh / reopen),
// fully independent of the Agent Chat's server-side conversations. Also swaps the sidebar
// panel when you switch tabs. Each chat calls window.ChatConvos.init(...) to bind its store.
(function () {
  const LS = (() => {
    try { localStorage.setItem("__t", "1"); localStorage.removeItem("__t"); return localStorage; }
    catch (e) { return null; }
  })();
  const mem = {};
  const readRaw = k => { if (LS) { try { return LS.getItem(k); } catch (e) {} } return mem[k]; };
  const writeRaw = (k, v) => { if (LS) { try { LS.setItem(k, v); return; } catch (e) {} } mem[k] = v; };
  const escapeHtml = s => String(s).replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));

  const keyC = m => "chatconvos_" + m;
  const keyA = m => "chatconvos_active_" + m;
  const newId = () => "c" + Date.now().toString(36) + Math.random().toString(36).slice(2, 6);

  function loadConvos(mode) {
    try { const a = JSON.parse(readRaw(keyC(mode)) || "[]"); return Array.isArray(a) ? a : []; }
    catch (e) { return []; }
  }
  function titleFrom(messages) {
    const u = messages.find(m => m.role === "user");
    if (!u) return "New chat";
    const t = u.content.trim().replace(/\s+/g, " ");
    return t.length > 42 ? t.slice(0, 42) + "…" : t;
  }

  function init(opts) {
    const mode = opts.mode;
    const panelEl = opts.panelEl;
    const onLoad = opts.onLoad || function () {};
    const listEl = panelEl.querySelector(".conv-list");
    const newBtn = panelEl.querySelector(".conv-new");

    let convos = loadConvos(mode);
    let activeId = readRaw(keyA(mode)) || (convos[0] && convos[0].id) || null;
    if (!convos.length) { const c = { id: newId(), title: "New chat", ts: Date.now(), messages: [] }; convos = [c]; activeId = c.id; }
    if (!convos.some(c => c.id === activeId)) activeId = convos[0].id;

    const persist = () => { writeRaw(keyC(mode), JSON.stringify(convos)); writeRaw(keyA(mode), activeId); };
    const active = () => convos.find(c => c.id === activeId) || convos[0];

    function renderList() {
      // A blank chat is a draft: listed as "New chat" only while it is the active one, dropped once you leave it.
      listEl.innerHTML = convos.filter(c => c.messages.length > 0 || c.id === activeId).map(c =>
        `<button class="conv-item ${c.id === activeId ? "active" : ""}" data-id="${c.id}">
           <div class="conv-title">${escapeHtml(c.title || "Conversation")}</div>
           <span class="conv-delete" data-del="${c.id}" title="Delete conversation" aria-label="Delete">×</span>
         </button>`).join("") || '<div class="conv-empty">No conversations yet</div>';
      listEl.querySelectorAll(".conv-item").forEach(b => b.addEventListener("click", e => {
        if (e.target.classList.contains("conv-delete")) return;
        switchTo(b.dataset.id);
      }));
      listEl.querySelectorAll(".conv-delete").forEach(x => x.addEventListener("click", e => {
        e.stopPropagation(); del(x.dataset.del);
      }));
    }
    function dropEmptyDrafts(keepId) { convos = convos.filter(c => c.messages.length > 0 || c.id === keepId); }
    function switchTo(id) {
      if (id === activeId) return;
      dropEmptyDrafts(id);
      activeId = id; persist(); renderList(); onLoad(active().messages);
    }
    function del(id) {
      convos = convos.filter(c => c.id !== id);
      const wasActive = id === activeId;
      if (!convos.length) convos = [{ id: newId(), title: "New chat", ts: Date.now(), messages: [] }];
      if (wasActive) { activeId = convos[0].id; onLoad(active().messages); }
      persist(); renderList();
    }
    function newChat() {
      let c = convos.find(x => x.messages.length === 0);   // reuse an empty one instead of piling up blanks
      const reused = !!c;
      if (!c) c = { id: newId(), title: "New chat", ts: Date.now(), messages: [] };
      convos = [c, ...convos.filter(x => x.id !== c.id && x.messages.length > 0)];   // blank on top, no other blanks
      activeId = c.id; persist(); renderList(); onLoad(active().messages);
      const el = listEl.querySelector(`.conv-item[data-id="${activeId}"]`);   // feedback: the "New chat" row appears at the top and flashes
      if (el) { el.classList.add("flash"); setTimeout(() => el.classList.remove("flash"), 800); }
      if (opts.onNew) { try { opts.onNew({ reused }); } catch (e) {} }
    }
    function append(msg, id) {   // id: the conversation the message belongs to (a late reply must not land in whichever chat is active now)
      const c = (id && convos.find(x => x.id === id)) || active(); if (!c) return;
      const firstMessage = c.messages.length === 0;
      c.messages.push(msg);
      if (msg.role === "user" && (c.title === "New chat" || !c.title)) c.title = titleFrom(c.messages);
      convos = [c, ...convos.filter(x => x.id !== c.id)];   // keep active on top
      persist(); renderList();
      if (firstMessage) {   // the draft just became a real conversation: show it appearing in the list
        const el = listEl.querySelector(`.conv-item[data-id="${c.id}"]`);
        if (el) { el.classList.add("flash"); setTimeout(() => el.classList.remove("flash"), 800); }
      }
    }

    if (newBtn) newBtn.addEventListener("click", newChat);
    renderList();
    return { messages: () => active().messages, messagesOf: id => ((convos.find(x => x.id === id) || {}).messages || []), activeId: () => activeId, append, newChat };
  }

  // ── Sidebar: show the active tab's conversation panel, hide the others ──
  document.addEventListener("DOMContentLoaded", () => {
    const aside = document.querySelector("aside.sidebar");
    if (!aside) return;
    const agentHeader = aside.querySelector(":scope > .sidebar-top");
    const agentList = document.getElementById("conv-list");
    const panels = Array.from(document.querySelectorAll(".conv-panel"));
    function apply(mode) {
      const isAgent = mode === "agent";
      if (agentHeader) agentHeader.style.display = isAgent ? "" : "none";
      if (agentList) agentList.style.display = isAgent ? "" : "none";
      panels.forEach(p => { p.style.display = (p.dataset.mode === mode) ? "" : "none"; });
    }
    document.querySelectorAll(".mode-tab").forEach(tab =>
      tab.addEventListener("click", () => apply(tab.dataset.mode)));
    // Follow whichever tab is already active (crop.js auto-clicks the Crop tab on ?view=crop before this handler is attached).
    const activeTab = document.querySelector(".mode-tab.active");
    apply(activeTab ? activeTab.dataset.mode : ((panels[0] && panels[0].dataset.mode) || "agent"));   // standalone WxCrop page: the single panel
  });

  window.ChatConvos = { init };
})();
