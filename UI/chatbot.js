(function () {
  if (document.getElementById("rl-chatbot-root")) return;

  let chatSessionId = (crypto && crypto.randomUUID) ? crypto.randomUUID() : "chat-" + Date.now();
  const WELCOME_MSG =
    "Hello! I'm RecruiterLens AI, your placement intelligence assistant. Ask me about companies, branches, recruitment years and historical placement trends at MIT Mysore.";

  const root = document.createElement("div");
  root.id = "rl-chatbot-root";
  root.innerHTML = `
    <button id="rl-chat-toggle" type="button" aria-label="Open RecruiterLens AI"
      style="background: linear-gradient(135deg, #7955F5 0%, #6D28D9 100%); box-shadow: 0 8px 28px rgba(121, 85, 245, 0.45); z-index: 9999; color: #F7F7FF;"
      class="fixed bottom-5 right-5 w-14 h-14 rounded-full flex items-center justify-center cursor-pointer transition-transform hover:scale-105">
      <svg class="w-6 h-6 pointer-events-none" fill="none" stroke="currentColor" viewBox="0 0 24 24">
        <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M8 10h.01M12 10h.01M16 10h.01M9 16H5a2 2 0 01-2-2V6a2 2 0 012-2h14a2 2 0 012 2v8a2 2 0 01-2 2h-5l-5 5v-5z"/>
      </svg>
    </button>

    <div id="rl-chat-panel"
      style="z-index: 9999; bottom: 5.5rem; background: #17172B; border-color: #7955F5; color: #F7F7FF;"
      class="hidden fixed right-4 sm:right-5 w-[calc(100vw-2rem)] sm:w-96 max-h-[78vh] flex flex-col rounded-2xl border shadow-2xl overflow-hidden transition-all">
      <div class="px-4 py-3 flex items-center justify-between" style="background: #101021; border-bottom: 1px solid #292943;">
        <div class="flex items-center gap-2.5">
          <div class="w-8 h-8 rounded-lg font-bold text-sm flex items-center justify-center" style="background: #7955F5; color: #F7F7FF;">AI</div>
          <div>
            <div class="text-sm font-bold leading-tight" style="color: #F7F7FF;">RecruiterLens AI</div>
            <div class="text-[11px] font-medium" style="color: #9B7CFF;">Agentic Placement Assistant</div>
          </div>
        </div>
        <div class="flex items-center gap-2">
          <button id="rl-chat-clear" title="Clear chat" class="text-[11px] px-2.5 py-1 rounded-md cursor-pointer" style="background: #1D1D35; border: 1px solid #292943; color: #F7F7FF;">Clear</button>
          <button id="rl-chat-close" aria-label="Close chat" class="text-lg leading-none px-1 cursor-pointer" style="color: #9999B2;">&times;</button>
        </div>
      </div>

      <div id="rl-chat-messages" class="flex-1 overflow-y-auto p-4 space-y-3 text-xs sm:text-sm" style="background: #090916;"></div>

      <form id="rl-chat-form" class="p-3 flex items-center gap-2" style="background: #101021; border-top: 1px solid #292943;">
        <input id="rl-chat-input" type="text" autocomplete="off" placeholder="Ask about companies, branches, years..."
          style="background: #17172B; border: 1px solid #292943; color: #F7F7FF;"
          class="flex-1 rounded-full px-3.5 py-2 text-xs sm:text-sm focus:outline-none" />
        <button type="submit" class="px-4 py-2 rounded-full text-xs font-semibold cursor-pointer shrink-0" style="background: #7955F5; color: #F7F7FF;">Send</button>
      </form>
    </div>
  `;
  document.body.appendChild(root);

  const toggleBtn = document.getElementById("rl-chat-toggle");
  const panel = document.getElementById("rl-chat-panel");
  const closeBtn = document.getElementById("rl-chat-close");
  const clearBtn = document.getElementById("rl-chat-clear");
  const messagesEl = document.getElementById("rl-chat-messages");
  const form = document.getElementById("rl-chat-form");
  const input = document.getElementById("rl-chat-input");

  function appendUserMsg(text) {
    const div = document.createElement("div");
    div.className = "flex justify-end";
    div.innerHTML = `<div class="max-w-[85%] rounded-2xl rounded-br-sm px-3.5 py-2 bg-red-600/90 text-white text-xs sm:text-sm">${escapeHtml(text)}</div>`;
    messagesEl.appendChild(div);
    messagesEl.scrollTop = messagesEl.scrollHeight;
  }

  function createBotMsg() {
    const wrapper = document.createElement("div");
    wrapper.className = "flex flex-col items-start space-y-1.5";
    wrapper.innerHTML = `
      <details class="w-full rounded-xl bg-black/50 border border-white/10 px-3 py-2 text-[11px] text-zinc-300">
        <summary class="cursor-pointer font-semibold text-red-400 select-none">Agent Activity</summary>
        <ul class="rl-agent-list mt-2 space-y-1 text-zinc-400"></ul>
      </details>
      <div class="rl-bot-body max-w-[95%] rounded-2xl rounded-bl-sm px-3.5 py-2.5 bg-[#181820] border border-white/10 text-zinc-100 text-xs sm:text-sm whitespace-pre-line">Thinking...</div>
      <button type="button" class="rl-copy-btn hidden text-[11px] text-zinc-400 hover:text-white cursor-pointer">Copy answer</button>
    `;
    messagesEl.appendChild(wrapper);
    messagesEl.scrollTop = messagesEl.scrollHeight;
    return wrapper;
  }

  function escapeHtml(str) {
    return str.replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  }

  function initWelcome() {
    messagesEl.innerHTML = `
      <div class="flex justify-start">
        <div class="max-w-[90%] rounded-2xl rounded-bl-sm px-3.5 py-2.5 bg-[#181820] border border-white/10 text-zinc-200 text-xs sm:text-sm">
          ${WELCOME_MSG}
        </div>
      </div>
    `;
  }

  initWelcome();

  toggleBtn.addEventListener("click", () => {
    panel.classList.toggle("hidden");
    if (!panel.classList.contains("hidden")) input.focus();
  });
  closeBtn.addEventListener("click", () => panel.classList.add("hidden"));

  clearBtn.addEventListener("click", async () => {
    await fetch("/api/conversation/reset", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ session_id: chatSessionId }),
    }).catch(() => {});
    chatSessionId = (crypto && crypto.randomUUID) ? crypto.randomUUID() : "chat-" + Date.now();
    initWelcome();
  });

  form.addEventListener("submit", (e) => {
    e.preventDefault();
    const q = input.value.trim();
    if (!q) return;
    input.value = "";
    appendUserMsg(q);

    const botEl = createBotMsg();
    const agentList = botEl.querySelector(".rl-agent-list");
    const botBody = botEl.querySelector(".rl-bot-body");
    const copyBtn = botEl.querySelector(".rl-copy-btn");
    const stages = {};

    const url = `/api/query/stream?query=${encodeURIComponent(q)}&session_id=${encodeURIComponent(chatSessionId)}`;
    const source = new EventSource(url);

    source.onmessage = (event) => {
      const payload = JSON.parse(event.data);
      if (payload.type === "result") {
        source.close();
        botBody.textContent = payload.answer || "No matching placement records found.";
        copyBtn.classList.remove("hidden");
        copyBtn.onclick = () => {
          navigator.clipboard.writeText(botBody.textContent);
          copyBtn.textContent = "Copied!";
          setTimeout(() => (copyBtn.textContent = "Copy answer"), 1500);
        };
        messagesEl.scrollTop = messagesEl.scrollHeight;
        return;
      }
      stages[payload.stage] = payload;
      agentList.innerHTML = Object.values(stages)
        .map((s) => `<li><strong class="text-zinc-200">${escapeHtml(s.label)}</strong>: ${escapeHtml(s.status)} — ${escapeHtml(s.detail || "")}</li>`)
        .join("");
      messagesEl.scrollTop = messagesEl.scrollHeight;
    };

    source.onerror = async () => {
      source.close();
      try {
        const res = await fetch("/api/query", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ query: q, session_id: chatSessionId }),
        });
        const data = await res.json();
        botBody.textContent = data.answer || "No matching placement records found.";
        copyBtn.classList.remove("hidden");
      } catch (err) {
        botBody.textContent = "Unable to reach RecruiterLens server. Please try again.";
      }
    };
  });
})();
