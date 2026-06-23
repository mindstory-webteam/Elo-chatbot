/*
 * Website AI Chatbot — embeddable widget
 * ---------------------------------------
 * Clients add the bot to their site with a single script tag:
 *
 *   <script src="https://YOUR_SERVER/widget/chatbot-widget.js"
 *           data-api-url="https://YOUR_SERVER"
 *           data-site-token="site_xxxxxxxx"
 *           data-languages="English,Hindi,Malayalam"
 *           data-title="Ask us anything"></script>
 *
 * Everything below is vanilla JS with no dependencies. All styles are scoped
 * under the .wcb- prefix and injected into a shadow-free container so they do
 * not collide with the host page.
 */
(function () {
  "use strict";

  // ---- Read config from the <script> tag that loaded us ----
  var self = document.currentScript;
  var API_URL = (self && self.getAttribute("data-api-url")) || window.location.origin;
  var SITE_TOKEN = (self && self.getAttribute("data-site-token")) || "";
  var LANGUAGES = ((self && self.getAttribute("data-languages")) || "English")
    .split(",")
    .map(function (s) { return s.trim(); })
    .filter(Boolean);
  var TITLE = (self && self.getAttribute("data-title")) || "Ask a question";

  if (!SITE_TOKEN) {
    console.error("[chatbot-widget] Missing data-site-token. The widget will not load.");
    return;
  }

  var history = [];          // [{role, content}]
  var currentLang = LANGUAGES[0];
  var open = false;
  var listening = false;

  // ---- Styles ----
  var css =
    ".wcb-root{position:fixed;bottom:20px;right:20px;z-index:2147483000;" +
    "font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,Helvetica,Arial,sans-serif}" +
    ".wcb-bubble{width:60px;height:60px;border-radius:50%;border:none;cursor:pointer;" +
    "background:#1d4ed8;color:#fff;box-shadow:0 6px 24px rgba(29,78,216,.4);" +
    "display:flex;align-items:center;justify-content:center;transition:transform .15s ease}" +
    ".wcb-bubble:hover{transform:scale(1.06)}" +
    ".wcb-bubble:focus-visible{outline:3px solid #93c5fd;outline-offset:2px}" +
    ".wcb-bubble svg{width:28px;height:28px}" +
    ".wcb-panel{position:absolute;bottom:76px;right:0;width:360px;max-width:calc(100vw - 32px);" +
    "height:520px;max-height:calc(100vh - 120px);background:#fff;border-radius:16px;" +
    "box-shadow:0 12px 48px rgba(0,0,0,.2);display:flex;flex-direction:column;overflow:hidden;" +
    "opacity:0;transform:translateY(8px);pointer-events:none;transition:opacity .18s ease,transform .18s ease}" +
    ".wcb-panel.wcb-show{opacity:1;transform:translateY(0);pointer-events:auto}" +
    ".wcb-head{background:#1d4ed8;color:#fff;padding:14px 16px;display:flex;align-items:center;gap:10px}" +
    ".wcb-head h3{margin:0;font-size:15px;font-weight:600;flex:1}" +
    ".wcb-lang{background:rgba(255,255,255,.15);color:#fff;border:1px solid rgba(255,255,255,.3);" +
    "border-radius:8px;padding:4px 6px;font-size:12px}" +
    ".wcb-lang option{color:#111}" +
    ".wcb-close{background:none;border:none;color:#fff;cursor:pointer;font-size:20px;line-height:1;padding:2px 6px}" +
    ".wcb-log{flex:1;overflow-y:auto;padding:14px;background:#f8fafc;display:flex;flex-direction:column;gap:10px}" +
    ".wcb-msg{max-width:85%;padding:9px 12px;border-radius:12px;font-size:14px;line-height:1.45;white-space:pre-wrap;word-wrap:break-word}" +
    ".wcb-user{align-self:flex-end;background:#1d4ed8;color:#fff;border-bottom-right-radius:4px}" +
    ".wcb-bot{align-self:flex-start;background:#fff;color:#0f172a;border:1px solid #e2e8f0;border-bottom-left-radius:4px}" +
    ".wcb-src{margin-top:6px;font-size:11px}" +
    ".wcb-src a{color:#1d4ed8;text-decoration:none;display:block;margin-top:2px}" +
    ".wcb-src a:hover{text-decoration:underline}" +
    ".wcb-typing{align-self:flex-start;color:#64748b;font-size:13px;font-style:italic}" +
    ".wcb-foot{display:flex;gap:8px;padding:10px;border-top:1px solid #e2e8f0;background:#fff;align-items:center}" +
    ".wcb-input{flex:1;border:1px solid #cbd5e1;border-radius:10px;padding:9px 12px;font-size:14px;outline:none}" +
    ".wcb-input:focus{border-color:#1d4ed8}" +
    ".wcb-icon-btn{border:none;background:#eef2ff;color:#1d4ed8;width:38px;height:38px;border-radius:10px;" +
    "cursor:pointer;display:flex;align-items:center;justify-content:center;flex:none}" +
    ".wcb-icon-btn:hover{background:#e0e7ff}" +
    ".wcb-icon-btn:focus-visible{outline:2px solid #1d4ed8;outline-offset:1px}" +
    ".wcb-icon-btn.wcb-active{background:#dc2626;color:#fff}" +
    ".wcb-icon-btn svg{width:18px;height:18px}" +
    "@media (prefers-reduced-motion: reduce){.wcb-bubble,.wcb-panel{transition:none}}";

  var style = document.createElement("style");
  style.textContent = css;
  document.head.appendChild(style);

  // ---- DOM ----
  var root = document.createElement("div");
  root.className = "wcb-root";

  var langOptions = LANGUAGES.map(function (l) {
    return '<option value="' + l + '">' + l + "</option>";
  }).join("");

  root.innerHTML =
    '<div class="wcb-panel" role="dialog" aria-label="Chat assistant">' +
    '  <div class="wcb-head">' +
    '    <h3>' + TITLE + "</h3>" +
    (LANGUAGES.length > 1
      ? '    <select class="wcb-lang" aria-label="Answer language">' + langOptions + "</select>"
      : "") +
    '    <button class="wcb-close" aria-label="Close chat">&times;</button>' +
    "  </div>" +
    '  <div class="wcb-log" id="wcb-log"></div>' +
    '  <div class="wcb-foot">' +
    '    <input class="wcb-input" id="wcb-input" type="text" placeholder="Type your question..." aria-label="Your question" />' +
    '    <button class="wcb-icon-btn" id="wcb-mic" aria-label="Speak your question" title="Speak">' +
    '      <svg viewBox="0 0 24 24" fill="currentColor"><path d="M12 14a3 3 0 0 0 3-3V5a3 3 0 0 0-6 0v6a3 3 0 0 0 3 3z"/><path d="M19 11a7 7 0 0 1-14 0H3a9 9 0 0 0 8 8.94V23h2v-3.06A9 9 0 0 0 21 11h-2z"/></svg>' +
    "    </button>" +
    '    <button class="wcb-icon-btn" id="wcb-send" aria-label="Send" title="Send">' +
    '      <svg viewBox="0 0 24 24" fill="currentColor"><path d="M2 21l21-9L2 3v7l15 2-15 2z"/></svg>' +
    "    </button>" +
    "  </div>" +
    "</div>" +
    '<button class="wcb-bubble" aria-label="Open chat assistant">' +
    '  <svg viewBox="0 0 24 24" fill="currentColor"><path d="M20 2H4a2 2 0 0 0-2 2v18l4-4h14a2 2 0 0 0 2-2V4a2 2 0 0 0-2-2z"/></svg>' +
    "</button>";

  document.body.appendChild(root);

  var panel = root.querySelector(".wcb-panel");
  var bubble = root.querySelector(".wcb-bubble");
  var closeBtn = root.querySelector(".wcb-close");
  var log = root.querySelector("#wcb-log");
  var input = root.querySelector("#wcb-input");
  var sendBtn = root.querySelector("#wcb-send");
  var micBtn = root.querySelector("#wcb-mic");
  var langSel = root.querySelector(".wcb-lang");

  if (langSel) {
    langSel.addEventListener("change", function () { currentLang = langSel.value; });
  }

  function escapeHtml(s) {
    var d = document.createElement("div");
    d.textContent = s;
    return d.innerHTML;
  }

  function addMessage(role, text, sources) {
    var el = document.createElement("div");
    el.className = "wcb-msg " + (role === "user" ? "wcb-user" : "wcb-bot");
    el.innerHTML = escapeHtml(text);

    if (sources && sources.length) {
      var box = document.createElement("div");
      box.className = "wcb-src";
      box.innerHTML = "Sources:";
      sources.slice(0, 3).forEach(function (s) {
        var a = document.createElement("a");
        a.href = s.url;
        a.target = "_blank";
        a.rel = "noopener";
        a.textContent = s.title || s.url;
        box.appendChild(a);
      });
      el.appendChild(box);
    }
    log.appendChild(el);
    log.scrollTop = log.scrollHeight;
    return el;
  }

  function showTyping() {
    var el = document.createElement("div");
    el.className = "wcb-typing";
    el.id = "wcb-typing";
    el.textContent = "Thinking...";
    log.appendChild(el);
    log.scrollTop = log.scrollHeight;
  }
  function hideTyping() {
    var t = document.getElementById("wcb-typing");
    if (t) t.remove();
  }

  function speak(text) {
    if (!("speechSynthesis" in window)) return;
    try {
      var u = new SpeechSynthesisUtterance(text);
      // Best-effort: match a voice to the chosen language where one exists.
      var map = { English: "en", Hindi: "hi", Malayalam: "ml", Spanish: "es", French: "fr", German: "de", Arabic: "ar", Chinese: "zh", Tamil: "ta" };
      var pref = map[currentLang] || "en";
      var voice = (window.speechSynthesis.getVoices() || []).find(function (v) {
        return v.lang && v.lang.toLowerCase().indexOf(pref) === 0;
      });
      if (voice) u.voice = voice;
      window.speechSynthesis.cancel();
      window.speechSynthesis.speak(u);
    } catch (e) { /* ignore */ }
  }

  function send(text, spoken) {
    text = (text || "").trim();
    if (!text) return;
    addMessage("user", text);
    history.push({ role: "user", content: text });
    input.value = "";
    showTyping();
    sendBtn.disabled = true;

    fetch(API_URL.replace(/\/$/, "") + "/api/chat", {
      method: "POST",
      headers: { "Content-Type": "application/json", "X-Site-Token": SITE_TOKEN },
      body: JSON.stringify({ message: text, language: currentLang, history: history.slice(0, -1) }),
    })
      .then(function (r) {
        if (!r.ok) throw new Error("HTTP " + r.status);
        return r.json();
      })
      .then(function (data) {
        hideTyping();
        addMessage("bot", data.answer, data.sources);
        history.push({ role: "assistant", content: data.answer });
        if (spoken) speak(data.answer);
      })
      .catch(function () {
        hideTyping();
        addMessage("bot", "Sorry, something went wrong. Please try again.");
      })
      .finally(function () {
        sendBtn.disabled = false;
        input.focus();
      });
  }

  // ---- Voice input (Web Speech API) ----
  var Recognition = window.SpeechRecognition || window.webkitSpeechRecognition;
  var recog = null;
  if (Recognition) {
    recog = new Recognition();
    recog.continuous = false;
    recog.interimResults = false;
    recog.onresult = function (e) {
      var said = e.results[0][0].transcript;
      send(said, true); // speak the answer back when the question was spoken
    };
    recog.onend = function () { listening = false; micBtn.classList.remove("wcb-active"); };
    recog.onerror = function () { listening = false; micBtn.classList.remove("wcb-active"); };
  } else {
    micBtn.style.display = "none"; // hide mic where the browser has no support
  }

  function langCode(name) {
    var map = { English: "en-US", Hindi: "hi-IN", Malayalam: "ml-IN", Spanish: "es-ES", French: "fr-FR", German: "de-DE", Arabic: "ar-SA", Chinese: "zh-CN", Tamil: "ta-IN" };
    return map[name] || "en-US";
  }

  // ---- Wire up events ----
  function toggle(forceOpen) {
    open = forceOpen != null ? forceOpen : !open;
    panel.classList.toggle("wcb-show", open);
    if (open) {
      if (!log.children.length) {
        addMessage("bot", "Hi! Ask me anything about this site.");
      }
      input.focus();
    }
  }

  bubble.addEventListener("click", function () { toggle(); });
  closeBtn.addEventListener("click", function () { toggle(false); });
  sendBtn.addEventListener("click", function () { send(input.value, false); });
  input.addEventListener("keydown", function (e) {
    if (e.key === "Enter") { e.preventDefault(); send(input.value, false); }
  });
  micBtn.addEventListener("click", function () {
    if (!recog) return;
    if (listening) { recog.stop(); return; }
    recog.lang = langCode(currentLang);
    try { recog.start(); listening = true; micBtn.classList.add("wcb-active"); } catch (e) {}
  });
})();
