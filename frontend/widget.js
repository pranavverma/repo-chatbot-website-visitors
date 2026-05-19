/**
 * Website Visitor Chatbot Widget
 *
 * Drop one <script> tag into any page to get a floating chat button
 * that opens a real-time streaming chat panel powered by the backend.
 *
 * Usage:
 *   <script
 *     src="https://your-backend.com/widget/widget.js"
 *     data-api-url="https://your-backend.com"
 *     data-title="Chat with us"
 *     data-primary-color="#2563eb"
 *     defer
 *   ></script>
 */

(function () {
  'use strict';

  // ── Configuration ──────────────────────────────────────────────────────────
  const scriptTag = document.currentScript || document.querySelector('script[data-api-url]');
  const API_URL     = (scriptTag && scriptTag.dataset.apiUrl)       || 'http://localhost:8000';
  const TITLE       = (scriptTag && scriptTag.dataset.title)        || 'Chat with us';
  const COLOR       = (scriptTag && scriptTag.dataset.primaryColor) || '#2563eb';

  // ── Visitor identity (persisted across page loads) ─────────────────────────
  let visitorId = localStorage.getItem('_cw_visitor_id');
  if (!visitorId) {
    visitorId = 'v_' + Math.random().toString(36).slice(2) + Date.now().toString(36);
    localStorage.setItem('_cw_visitor_id', visitorId);
  }
  let sessionId = sessionStorage.getItem('_cw_session_id') || null;

  // ── Inject widget CSS ──────────────────────────────────────────────────────
  const style = document.createElement('style');
  style.textContent = `
    #cw-root * { box-sizing: border-box; font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif; }
    #cw-btn {
      position: fixed; bottom: 24px; right: 24px; z-index: 9999;
      width: 56px; height: 56px; border-radius: 50%;
      background: ${COLOR}; color: #fff; border: none;
      box-shadow: 0 4px 16px rgba(0,0,0,.2);
      cursor: pointer; font-size: 26px; display: flex;
      align-items: center; justify-content: center;
      transition: transform .15s;
    }
    #cw-btn:hover { transform: scale(1.08); }
    #cw-panel {
      position: fixed; bottom: 90px; right: 24px; z-index: 9998;
      width: 360px; max-height: 520px; border-radius: 16px;
      background: #fff; box-shadow: 0 8px 32px rgba(0,0,0,.15);
      display: flex; flex-direction: column; overflow: hidden;
      transition: opacity .2s, transform .2s; opacity: 0;
      pointer-events: none; transform: translateY(12px);
    }
    #cw-panel.open { opacity: 1; pointer-events: all; transform: translateY(0); }
    #cw-header {
      background: ${COLOR}; color: #fff; padding: 14px 16px;
      font-weight: 600; font-size: 15px; display: flex;
      align-items: center; justify-content: space-between;
    }
    #cw-close { background: none; border: none; color: #fff; font-size: 20px; cursor: pointer; }
    #cw-messages {
      flex: 1; overflow-y: auto; padding: 12px; display: flex;
      flex-direction: column; gap: 8px;
    }
    .cw-msg {
      max-width: 82%; padding: 9px 13px; border-radius: 14px;
      font-size: 14px; line-height: 1.45; word-break: break-word;
    }
    .cw-msg.user {
      align-self: flex-end; background: ${COLOR}; color: #fff;
      border-bottom-right-radius: 4px;
    }
    .cw-msg.bot {
      align-self: flex-start; background: #f1f5f9; color: #1e293b;
      border-bottom-left-radius: 4px;
    }
    .cw-msg.typing { opacity: .65; font-style: italic; }
    #cw-footer { padding: 10px 12px; border-top: 1px solid #e2e8f0; display: flex; gap: 8px; }
    #cw-input {
      flex: 1; border: 1px solid #cbd5e1; border-radius: 10px;
      padding: 8px 12px; font-size: 14px; outline: none;
      transition: border-color .15s;
    }
    #cw-input:focus { border-color: ${COLOR}; }
    #cw-send {
      background: ${COLOR}; color: #fff; border: none;
      border-radius: 10px; padding: 8px 14px; cursor: pointer;
      font-size: 14px; font-weight: 600; transition: opacity .15s;
    }
    #cw-send:disabled { opacity: .5; cursor: default; }
    @media (max-width: 420px) { #cw-panel { width: calc(100vw - 32px); right: 16px; } }
  `;
  document.head.appendChild(style);

  // ── Build widget DOM ───────────────────────────────────────────────────────
  const root = document.createElement('div');
  root.id = 'cw-root';
  root.innerHTML = `
    <button id="cw-btn" aria-label="Open chat">💬</button>
    <div id="cw-panel" role="dialog" aria-label="${TITLE}">
      <div id="cw-header">
        <span>${TITLE}</span>
        <button id="cw-close" aria-label="Close chat">✕</button>
      </div>
      <div id="cw-messages"></div>
      <div id="cw-footer">
        <input id="cw-input" type="text" placeholder="Type a message…" autocomplete="off" />
        <button id="cw-send">Send</button>
      </div>
    </div>
  `;
  document.body.appendChild(root);

  const panel    = document.getElementById('cw-panel');
  const messages = document.getElementById('cw-messages');
  const input    = document.getElementById('cw-input');
  const sendBtn  = document.getElementById('cw-send');

  // ── WebSocket state ────────────────────────────────────────────────────────
  let ws            = null;
  let botBubble     = null;  // current streaming bubble
  let isStreaming   = false;

  // ── Session bootstrap ──────────────────────────────────────────────────────
  async function ensureSession() {
    if (sessionId) return sessionId;
    try {
      const res = await fetch(`${API_URL}/chat/session`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          visitor_id: visitorId,
          page_url: location.href,
          session_id: null,
          metadata: { referrer: document.referrer, user_agent: navigator.userAgent },
        }),
      });
      const data = await res.json();
      sessionId = data.session_id;
      sessionStorage.setItem('_cw_session_id', sessionId);
    } catch {
      appendMessage('bot', '⚠️ Could not connect to chat server.');
    }
    return sessionId;
  }

  async function connectWS() {
    const sid = await ensureSession();
    if (!sid) return;
    const wsUrl = API_URL.replace(/^http/, 'ws') + `/chat/ws/${sid}`;
    ws = new WebSocket(wsUrl);

    ws.onmessage = (e) => {
      if (e.data === '<<END>>') {
        isStreaming = false;
        botBubble   = null;
        setInputEnabled(true);
        return;
      }
      if (e.data.startsWith('ERROR:')) {
        appendMessage('bot', e.data);
        return;
      }
      // Stream token into existing bubble or create one
      if (!botBubble) {
        botBubble = appendMessage('bot', '');
      }
      botBubble.textContent += e.data;
      scrollToBottom();
    };

    ws.onclose = () => { ws = null; };
    ws.onerror = () => appendMessage('bot', '⚠️ Connection lost. Refresh to reconnect.');
  }

  // ── Message helpers ────────────────────────────────────────────────────────
  function appendMessage(role, text) {
    const el = document.createElement('div');
    el.className = `cw-msg ${role}`;
    el.textContent = text;
    messages.appendChild(el);
    scrollToBottom();
    return el;
  }

  function scrollToBottom() {
    messages.scrollTop = messages.scrollHeight;
  }

  function setInputEnabled(enabled) {
    input.disabled  = !enabled;
    sendBtn.disabled = !enabled;
    if (enabled) input.focus();
  }

  async function sendMessage() {
    const text = input.value.trim();
    if (!text || isStreaming) return;

    if (!ws || ws.readyState !== WebSocket.OPEN) {
      await connectWS();
      if (!ws) return;
      // Brief wait for handshake
      await new Promise(r => setTimeout(r, 200));
    }

    appendMessage('user', text);
    input.value   = '';
    isStreaming   = true;
    setInputEnabled(false);
    ws.send(text);
  }

  // ── Panel toggle ───────────────────────────────────────────────────────────
  let opened = false;

  document.getElementById('cw-btn').addEventListener('click', async () => {
    opened = !opened;
    panel.classList.toggle('open', opened);
    if (opened && !ws) {
      const greeting = appendMessage('bot', 'typing…');
      greeting.classList.add('typing');
      await connectWS();
      greeting.remove();
      appendMessage('bot', `Hi there! ${TITLE.toLowerCase().includes('help') ? 'How can I help you today?' : 'How can I assist you?'}`);
      input.focus();
    }
  });

  document.getElementById('cw-close').addEventListener('click', () => {
    opened = false;
    panel.classList.remove('open');
  });

  // ── Send on button click or Enter key ─────────────────────────────────────
  sendBtn.addEventListener('click', sendMessage);
  input.addEventListener('keydown', (e) => {
    if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); sendMessage(); }
  });
})();
