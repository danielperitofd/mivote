(() => {
  const ceoToggle = document.querySelector('[data-ceo-toggle]');
  if (ceoToggle) ceoToggle.addEventListener('click', () => {
    const shell = document.getElementById('ceoShell');
    const mobile = window.matchMedia('(max-width: 760px)').matches;
    shell.classList.toggle(mobile ? 'mobile-open' : 'collapsed');
    ceoToggle.setAttribute('aria-expanded', String(mobile ? shell.classList.contains('mobile-open') : !shell.classList.contains('collapsed')));
  });
  const nav = document.querySelector('[data-nav-toggle]');
  nav?.addEventListener('click', () => {
    const open = document.querySelector('.site-header').classList.toggle('open');
    nav.setAttribute('aria-expanded', String(open));
    nav.setAttribute('aria-label', open ? 'Fechar menu' : 'Abrir menu');
  });
  nav?.addEventListener('keydown', event => {
    if (event.key === 'Escape') {
      document.querySelector('.site-header')?.classList.remove('open');
      nav.setAttribute('aria-expanded', 'false');
    }
  });
  document.querySelectorAll('#publicNav a').forEach(link => link.addEventListener('click', () => {
    document.querySelector('.site-header')?.classList.remove('open');
    nav?.setAttribute('aria-expanded', 'false');
    nav?.setAttribute('aria-label', 'Abrir menu');
  }));
  const sidebar = document.querySelector('[data-sidebar-toggle]');
  sidebar?.setAttribute('aria-expanded', String(!matchMedia('(max-width:760px)').matches));
  sidebar?.addEventListener('click', () => {
    const shell = document.querySelector('#appShell');
    const mobile = matchMedia('(max-width:760px)').matches;
    const open = shell.classList.toggle(mobile ? 'mobile-open' : 'collapsed');
    sidebar.setAttribute('aria-expanded', String(mobile ? open : !open));
    if (mobile) document.querySelector('[data-sidebar-backdrop]')?.toggleAttribute('hidden', !open);
  });
  document.querySelector('[data-sidebar-backdrop]')?.addEventListener('click', () => {
    document.querySelector('#appShell')?.classList.remove('mobile-open');
    document.querySelector('[data-sidebar-backdrop]').hidden = true;
    sidebar?.setAttribute('aria-expanded', 'false');
  });
  const editorTabs = document.querySelector('.editor-mobile-tabs');
  const editorIsTabbed = () => editorTabs && getComputedStyle(editorTabs).display !== 'none';
  const syncEditorPanels = () => {
    const active = document.querySelector('[data-editor-tab].active')?.dataset.editorTab || 'questions';
    document.querySelectorAll('[data-editor-panel]').forEach(panel => {
      panel.hidden = Boolean(editorIsTabbed()) && panel.dataset.editorPanel !== active;
    });
  };
  document.querySelectorAll('[data-editor-tab]').forEach(button => button.addEventListener('click', () => {
    document.querySelectorAll('[data-editor-tab]').forEach(tab => {
      const active = tab === button;
      tab.classList.toggle('active', active);
      tab.setAttribute('aria-selected', String(active));
    });
    syncEditorPanels();
  }));
  if (editorIsTabbed()) {
    if (location.search.includes('question=')) document.querySelector('[data-editor-tab="edit"]')?.click();
  }
  syncEditorPanels();
  if (editorTabs) {
    const editorMain = document.querySelector('.editor-main');
    if (editorMain && 'ResizeObserver' in window) new ResizeObserver(syncEditorPanels).observe(editorMain);
    window.addEventListener('resize', syncEditorPanels);
  }
  document.querySelectorAll('form[data-single-submit]').forEach(form => form.addEventListener('submit', () => {
    const button = form.querySelector('[type=submit]');
    if (button) { button.disabled = true; button.setAttribute('aria-busy', 'true'); }
  }));
  document.querySelectorAll('[data-preview]').forEach(button => button.addEventListener('click', () => {
    document.querySelectorAll('[data-preview]').forEach(item => {
      const active = item === button;
      item.classList.toggle('active', active);
      item.setAttribute('aria-pressed', String(active));
    });
    document.querySelectorAll('[data-preview-panel]').forEach(panel => panel.hidden = panel.dataset.previewPanel !== button.dataset.preview);
  }));
  document.querySelectorAll('form[data-confirm]').forEach(form => form.addEventListener('submit', event => {
    if (!window.confirm(form.dataset.confirm)) event.preventDefault();
  }));
  const timeoutPolicy = document.querySelector('[data-timeout-policy]');
  if (timeoutPolicy) {
    const field = document.querySelector('[data-timeout-field]');
    const input = field.querySelector('input');
    const updateTimeout = () => {
      const custom = timeoutPolicy.value === 'custom';
      field.hidden = !custom;
      input.disabled = !custom;
      input.required = custom;
    };
    timeoutPolicy.addEventListener('change', updateTimeout);
    updateTimeout();
  }
  document.querySelectorAll('[data-copy]').forEach(button => button.addEventListener('click', async () => {
    try {
      await navigator.clipboard.writeText(button.dataset.copy);
      button.textContent = 'Copiado';
      setTimeout(() => { button.textContent = button.dataset.copy.length === 6 ? 'Copiar PIN' : 'Copiar link'; }, 1800);
    } catch {
      button.textContent = 'Cópia indisponível';
    }
  }));
  const deadline = document.querySelector('[data-live-deadline]');
  let serverOffsetMs = 0;
  const livePoll = document.querySelector('[data-live-poll]');
  if (livePoll) {
    let failures = 0;
    let socket = null;
    let healthy = false;
    let attempts = 0;
    let reconnectTimer = null;
    let heartbeatTimer = null;
    let lastSync = 0;
    let stopped = false;
    let pollInFlight = false;
    let pendingPoll = false;
    let connectTimeout = null;
    const participantView = !livePoll.dataset.loginUrl;
    const renderedRevision = Number(livePoll.dataset.revision);
    const setStatus = message => { livePoll.textContent = message; };
    const stopSync = (message, offerLogin = false) => {
      if (stopped) return;
      stopped = true;
      healthy = false;
      clearTimeout(reconnectTimer);
      clearInterval(heartbeatTimer);
      clearTimeout(connectTimeout);
      const oldSocket = socket;
      socket = null;
      oldSocket?.close();
      setStatus(message);
      if (offerLogin && livePoll.dataset.loginUrl) {
        const link = document.createElement('a');
        link.href = `${livePoll.dataset.loginUrl}?next=${encodeURIComponent(location.pathname + location.search)}`;
        link.textContent = 'Entrar novamente';
        livePoll.append(' ', link);
      }
    };
    const poll = async () => {
      if ((document.hidden && !participantView) || stopped) return;
      if (pollInFlight) { pendingPoll = true; return; }
      pollInFlight = true;
      const controller = new AbortController();
      const timeout = setTimeout(() => controller.abort(), 8000);
      try {
        const response = await fetch(livePoll.dataset.livePoll, {credentials: 'same-origin', cache: 'no-store', signal: controller.signal});
        if (response.redirected && livePoll.dataset.loginUrl && new URL(response.url).pathname === livePoll.dataset.loginUrl) {
          stopSync('Sua autenticação expirou.', true);
          return;
        }
        if (response.status === 401 || response.status === 403) {
          stopSync(livePoll.dataset.loginUrl ? 'Sua autenticação expirou ou o acesso foi revogado.' : 'Sua participação não está mais autorizada.', Boolean(livePoll.dataset.loginUrl));
          return;
        }
        if (response.status === 404) {
          stopSync('Esta sessão não está mais acessível.');
          return;
        }
        if (!response.ok) throw new Error('Consulta indisponível');
        if (!response.headers.get('content-type')?.includes('application/json')) {
          stopSync('O acesso à sessão precisa ser renovado. Abra novamente o link de participação.');
          return;
        }
        const state = await response.json();
        failures = 0;
        lastSync = Date.now();
        if (!healthy) setStatus('Conectado via HTTP · participação disponível');
        if (deadline && state.server_now) {
          const serverNow = Date.parse(state.server_now);
          if (Number.isFinite(serverNow)) serverOffsetMs = serverNow - Date.now();
          if (state.deadline) deadline.dataset.liveDeadline = state.deadline;
          deadline.toggleAttribute('data-live-paused', Boolean(state.paused));
        }
        if (Number(state.revision) > renderedRevision) { location.reload(); return; }
        document.querySelectorAll('[data-live-stat]').forEach(element => {
          const value = state[element.dataset.liveStat];
          if (value !== undefined) element.textContent = value === null ? 'indisponível' : String(value);
        });
      } catch {
        failures += 1;
        if (failures > 1) setStatus('Sem conexão com o servidor. Verifique a rede e tente recarregar.');
      } finally {
        clearTimeout(timeout);
        pollInFlight = false;
        if (pendingPoll && !stopped) { pendingPoll = false; poll(); }
      }
    };
    const connect = () => {
      if (stopped || !livePoll.dataset.liveWs || !('WebSocket' in window) || socket) return;
      const scheme = location.protocol === 'https:' ? 'wss:' : 'ws:';
      try { socket = new WebSocket(`${scheme}//${location.host}${livePoll.dataset.liveWs}`); }
      catch { socket = null; poll(); return; }
      setStatus('Conectando em tempo real…');
      connectTimeout = setTimeout(() => {
        if (socket?.readyState === WebSocket.CONNECTING) socket.close();
      }, 8000);
      socket.onopen = () => {
        clearTimeout(connectTimeout);
        healthy = true;
        attempts = 0;
        setStatus('Conectado em tempo real');
        poll();
        clearInterval(heartbeatTimer);
        heartbeatTimer = setInterval(() => {
          if (socket?.readyState === WebSocket.OPEN) socket.send(JSON.stringify({type: 'heartbeat'}));
        }, 15000);
      };
      socket.onmessage = event => {
        try {
          const message = JSON.parse(event.data);
          if (message.type === 'snapshot' || (typeof message.revision === 'number' && message.type !== 'participant.presence_changed')) {
            if (message.revision > renderedRevision) { location.reload(); return; }
          }
          if (['participant.presence_changed', 'participant.joined', 'response.count_changed'].includes(message.type)) poll();
          if (message.type === 'presence.unavailable') { setStatus('Presença temporariamente indisponível'); poll(); }
        } catch { setStatus('Evento inválido. Sincronizando por HTTP.'); poll(); }
      };
      socket.onclose = event => {
        clearTimeout(connectTimeout);
        socket = null;
        healthy = false;
        clearInterval(heartbeatTimer);
        if (stopped) return;
        if (event.code === 4403) {
          stopSync('Sua autenticação expirou ou o acesso foi revogado.', Boolean(livePoll.dataset.loginUrl));
          return;
        }
        setStatus('Reconectando em tempo real…');
        poll();
        const delay = attempts < 8 ? Math.min(30000, 1000 * 2 ** attempts) + Math.random() * 500 : 60000;
        attempts += 1;
        reconnectTimer = setTimeout(connect, delay);
      };
      socket.onerror = () => socket?.close();
    };
    connect();
    poll();
    setInterval(() => {
      if (!stopped && (!healthy || Date.now() - lastSync > 60000)) poll();
    }, 5000);
    document.addEventListener('visibilitychange', () => {
      if (!document.hidden && !healthy && !socket) {
        attempts = 0;
        clearTimeout(reconnectTimer);
        connect();
      }
    });
    window.addEventListener('beforeunload', () => { clearTimeout(reconnectTimer); socket?.close(); });
  }
  if (deadline) setInterval(() => {
    if (deadline.hasAttribute('data-live-paused')) { deadline.textContent = 'Cronômetro pausado'; return; }
    const remaining = Math.max(0, Math.ceil((Date.parse(deadline.dataset.liveDeadline) - (Date.now() + serverOffsetMs)) / 1000));
    deadline.textContent = remaining ? `${remaining}s restantes` : 'Prazo atingido · aguardando processamento no servidor';
    document.querySelectorAll('[data-deadline-vote-form] input, [data-deadline-vote-form] button').forEach(control => {
      if (!remaining && !control.disabled) { control.disabled = true; control.dataset.deadlineDisabled = 'true'; }
      else if (remaining && control.dataset.deadlineDisabled && control.getAttribute('aria-busy') !== 'true') {
        control.disabled = false;
        delete control.dataset.deadlineDisabled;
      }
    });
  }, 1000);
})();
