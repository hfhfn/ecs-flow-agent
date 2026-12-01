(() => {
  'use strict';

  const STORAGE = {
    session: 'ecsflow.session',
    messages: 'ecsflow.messages',
    api: 'ecsflow.api',
    user: 'ecsflow.user',
    runtime: 'ecsflow.runtime',
  };
  const MAX_MESSAGES = 120;
  const FILE_DEFAULT_API = 'http://127.0.0.1:8090';
  const RUNTIME_LABELS = { yaml: 'YAML Flow', langgraph: 'LangGraph' };

  const $ = (selector, root = document) => root.querySelector(selector);
  const $$ = (selector, root = document) => Array.from(root.querySelectorAll(selector));

  function readStorage(key) {
    try { return localStorage.getItem(key); } catch { return null; }
  }
  function writeStorage(key, value) {
    try { localStorage.setItem(key, value); } catch { /* ignore */ }
  }
  function readMessages() {
    try {
      const parsed = JSON.parse(readStorage(STORAGE.messages) || '[]');
      return Array.isArray(parsed) ? parsed : [];
    } catch {
      return [];
    }
  }
  function saveMessages() {
    const messages = state.messages.slice(-MAX_MESSAGES);
    writeStorage(STORAGE.messages, JSON.stringify(messages));
  }
  function newSessionId() {
    if (window.crypto && typeof window.crypto.randomUUID === 'function') {
      return window.crypto.randomUUID();
    }
    return `web-${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 10)}`;
  }

  const state = {
    sessionId: readStorage(STORAGE.session) || newSessionId(),
    messages: readMessages(),
    apiBase: readStorage(STORAGE.api) ?? (location.protocol === 'file:' ? FILE_DEFAULT_API : ''),
    userId: readStorage(STORAGE.user) || '1001',
    runtime: readStorage(STORAGE.runtime) === 'langgraph' ? 'langgraph' : 'yaml',
    busy: false,
  };

  const els = {
    messageList: $('#messageList'),
    messageInput: $('#messageInput'),
    composer: $('#composer'),
    sendBtn: $('#sendBtn'),
    statusPill: $('#statusPill'),
    statusText: $('#statusText'),
    userIdSelect: $('#userIdSelect'),
    railUserId: $('#railUserId'),
    railSession: $('#railSession'),
    railRuntime: $('#railRuntime'),
    runtimeSelect: $('#runtimeSelect'),
    runtimeLabel: $('#runtimeLabel'),
    resetBtn: $('#resetBtn'),
    railResetBtn: $('#railResetBtn'),
    settingsBtn: $('#settingsBtn'),
    settingsDialog: $('#settingsDialog'),
    settingsForm: $('#settingsForm'),
    apiBaseInput: $('#apiBaseInput'),
  };

  function api(path) {
    const base = (state.apiBase || '').replace(/\/+$/, '');
    return `${base}${path}`;
  }

  function setStatus(online, text) {
    els.statusPill.classList.toggle('is-online', online);
    els.statusPill.classList.toggle('is-offline', online === false);
    els.statusText.textContent = text || (online ? '在线' : '离线');
  }

  function setBusy(busy) {
    state.busy = busy;
    els.messageInput.disabled = busy;
    els.sendBtn.disabled = busy;
    els.runtimeSelect.disabled = busy;
    els.userIdSelect.disabled = busy;
    $$('.reply-option, .service-card, .quick-bar button, .ask-link').forEach((button) => {
      button.disabled = busy;
    });
    els.messageList.setAttribute('aria-busy', busy ? 'true' : 'false');
  }

  function formatTime(ts) {
    const date = new Date(ts || Date.now());
    return date.toLocaleTimeString('zh-CN', { hour: '2-digit', minute: '2-digit' });
  }

  function appendRichText(container, text) {
    const lines = String(text || '').split('\n');
    for (const rawLine of lines) {
      const line = document.createElement('div');
      line.className = 'text-line';
      if (!rawLine.trim()) {
        line.classList.add('spacer');
        container.appendChild(line);
        continue;
      }

      let content = rawLine;
      const bulletMatch = rawLine.match(/^\s*-\s+(.*)$/);
      if (bulletMatch) {
        const bullet = document.createElement('span');
        bullet.className = 'bullet';
        bullet.textContent = '•';
        line.appendChild(bullet);
        content = bulletMatch[1];
      }

      content.split(/(\*\*[^*]+\*\*)/g).forEach((part) => {
        if (!part) return;
        if (part.startsWith('**') && part.endsWith('**')) {
          const strong = document.createElement('strong');
          strong.textContent = part.slice(2, -2);
          line.appendChild(strong);
        } else {
          line.appendChild(document.createTextNode(part));
        }
      });
      container.appendChild(line);
    }
  }

  function renderButtons(buttons) {
    if (!Array.isArray(buttons) || buttons.length === 0) return null;
    const wrap = document.createElement('div');
    wrap.className = 'reply-options';
    const useCards = buttons.some((button) => {
      const title = String(button.title || '');
      return title.includes('\n') || title.length > 28;
    });
    if (useCards) wrap.classList.add('cards');

    for (const buttonData of buttons) {
      const payload = buttonData.payload || '';
      const title = String(buttonData.title || '选择').trim();
      const button = document.createElement('button');
      button.type = 'button';
      button.className = 'reply-option' + (useCards ? ' is-card' : '');
      button.textContent = title;
      button.disabled = state.busy;
      button.addEventListener('click', () => {
        if (state.busy) return;
        sendMessage(title, payload);
      });
      wrap.appendChild(button);
    }
    return wrap;
  }

  function appendMessage(message, persist = true) {
    const role = message.role || 'bot';
    const row = document.createElement('div');
    row.className = `message ${role}`;

    if (role !== 'system') {
      const avatar = document.createElement('span');
      avatar.className = 'message-avatar';
      avatar.textContent = role === 'user' ? '我' : '云';
      row.appendChild(avatar);
    }

    const body = document.createElement('div');
    body.className = 'message-body';
    const bubble = document.createElement('div');
    bubble.className = 'bubble';
    const text = document.createElement('div');
    text.className = 'bubble-text';
    appendRichText(text, message.text || '');
    bubble.appendChild(text);

    if (message.image) {
      const image = document.createElement('img');
      image.src = message.image;
      image.alt = '';
      image.loading = 'lazy';
      image.style.maxWidth = '100%';
      image.style.borderRadius = '8px';
      image.style.marginTop = '8px';
      bubble.appendChild(image);
    }

    const options = renderButtons(message.buttons);
    if (options) bubble.appendChild(options);
    body.appendChild(bubble);

    if (role !== 'system') {
      const meta = document.createElement('div');
      meta.className = 'meta';
      meta.textContent = formatTime(message.ts);
      body.appendChild(meta);
    }

    row.appendChild(body);
    els.messageList.appendChild(row);
    scrollToBottom();

    if (persist) {
      state.messages.push({
        role,
        text: message.text || '',
        buttons: message.buttons || [],
        image: message.image || null,
        ts: message.ts || Date.now(),
      });
      saveMessages();
    }
  }

  function scrollToBottom() {
    requestAnimationFrame(() => {
      els.messageList.scrollTop = els.messageList.scrollHeight;
    });
  }

  function showTyping() {
    removeTyping();
    const row = document.createElement('div');
    row.className = 'message bot typing';
    row.id = 'typingIndicator';
    row.innerHTML = '<span class="message-avatar">云</span><div class="message-body"><div class="bubble"><span class="typing-dot"></span><span class="typing-dot"></span><span class="typing-dot"></span></div></div>';
    els.messageList.appendChild(row);
    scrollToBottom();
  }

  function removeTyping() {
    const typing = $('#typingIndicator');
    if (typing) typing.remove();
  }

  function wait(ms) {
    return new Promise((resolve) => setTimeout(resolve, ms));
  }

  async function sendMessage(displayText, payload = null) {
    const text = String(displayText || '').trim();
    if (!text || state.busy) return;

    appendMessage({ role: 'user', text });
    els.messageInput.value = '';
    resizeInput();
    setBusy(true);
    showTyping();

    try {
      const response = await fetch(api('/api/chat'), {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          sender: state.sessionId,
          message: payload || text,
          user_id: state.userId,
          runtime: state.runtime,
        }),
      });
      const data = await response.json().catch(() => ({}));
      if (!response.ok) {
        throw new Error(data.detail || `HTTP ${response.status}`);
      }
      removeTyping();

      const messages = Array.isArray(data.messages) ? data.messages : [];
      if (messages.length === 0) {
        appendMessage({ role: 'bot', text: '处理完成，但暂时没有返回内容。' });
      } else {
        for (let index = 0; index < messages.length; index += 1) {
          if (index > 0) await wait(140);
          const message = messages[index];
          appendMessage({
            role: 'bot',
            text: message.text || '',
            buttons: message.buttons || [],
            image: message.image || null,
          });
        }
      }
      setStatus(true, '在线');
    } catch (error) {
      removeTyping();
      setStatus(false, '离线');
      appendMessage({
        role: 'system',
        text: `连接客服服务失败：${error.message}。请确认后端已启动，或在「设置」里检查 API 地址。`,
      });
    } finally {
      setBusy(false);
      els.messageInput.focus();
    }
  }

  function resizeInput() {
    const input = els.messageInput;
    input.style.height = 'auto';
    input.style.height = `${Math.min(input.scrollHeight, 150)}px`;
  }

  function updateRail() {
    const label = RUNTIME_LABELS[state.runtime] || RUNTIME_LABELS.yaml;
    els.userIdSelect.value = state.userId;
    els.railUserId.textContent = state.userId;
    els.railSession.textContent = state.sessionId.slice(0, 8);
    els.runtimeSelect.value = state.runtime;
    els.runtimeLabel.textContent = label;
    els.railRuntime.textContent = label;
  }

  function resetConversation(notice = '') {
    const oldSession = state.sessionId;
    fetch(api(`/api/reset/${encodeURIComponent(oldSession)}`), { method: 'POST' }).catch(() => {});
    state.sessionId = newSessionId();
    writeStorage(STORAGE.session, state.sessionId);
    state.messages = [];
    saveMessages();
    els.messageList.replaceChildren();
    updateRail();
    showWelcome();
    if (notice) appendMessage({ role: 'system', text: notice });
    checkHealth();
  }

  function showWelcome() {
    appendMessage({
      role: 'bot',
      text: '您好，我是云选商城智能客服。可以帮您查询订单、跟踪物流、办理售后，也可以推荐商品。\n\n可以点击左侧快捷服务，或直接输入问题。',
    });
  }

  async function checkHealth() {
    setStatus(null, '连接中');
    try {
      const response = await fetch(api('/api/health'), { cache: 'no-store' });
      if (!response.ok) throw new Error(`HTTP ${response.status}`);
      const data = await response.json();
      const ready = state.runtime === 'langgraph'
        ? Boolean(data.langgraph_ready)
        : Boolean(data.agent_ready);
      setStatus(ready, ready ? '在线' : '加载中');
    } catch {
      setStatus(false, '离线');
    }
  }

  function openSettings() {
    els.apiBaseInput.value = state.apiBase || '';
    els.settingsDialog.showModal();
  }

  // 事件绑定
  els.composer.addEventListener('submit', (event) => {
    event.preventDefault();
    sendMessage(els.messageInput.value);
  });

  els.messageInput.addEventListener('input', resizeInput);
  els.messageInput.addEventListener('keydown', (event) => {
    if (event.key === 'Enter' && !event.shiftKey) {
      event.preventDefault();
      els.composer.requestSubmit();
    }
  });

  $$('[data-prompt]').forEach((button) => {
    button.addEventListener('click', () => {
      if (!state.busy) sendMessage(button.dataset.prompt || '');
    });
  });

  els.userIdSelect.addEventListener('change', () => {
    state.userId = els.userIdSelect.value;
    writeStorage(STORAGE.user, state.userId);
    updateRail();
    appendMessage({ role: 'system', text: `已切换到用户 ${state.userId}` });
  });

  els.runtimeSelect.addEventListener('change', () => {
    const next = els.runtimeSelect.value === 'langgraph' ? 'langgraph' : 'yaml';
    if (next === state.runtime) return;
    state.runtime = next;
    writeStorage(STORAGE.runtime, state.runtime);
    resetConversation(`已切换到 ${RUNTIME_LABELS[state.runtime]}，开始新会话`);
  });

  els.resetBtn.addEventListener('click', () => resetConversation());
  els.railResetBtn.addEventListener('click', () => resetConversation());
  els.settingsBtn.addEventListener('click', openSettings);

  els.settingsForm.addEventListener('submit', (event) => {
    if (event.submitter && event.submitter.value === 'cancel') return;
    state.apiBase = els.apiBaseInput.value.trim().replace(/\/+$/, '');
    writeStorage(STORAGE.api, state.apiBase);
    checkHealth();
  });

  // 初始化
  writeStorage(STORAGE.session, state.sessionId);
  updateRail();
  if (state.messages.length === 0) {
    showWelcome();
  } else {
    state.messages.forEach((message) => appendMessage(message, false));
    scrollToBottom();
  }
  checkHealth();
})();
