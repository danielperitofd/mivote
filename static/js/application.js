(() => {
  const nav = document.querySelector('[data-nav-toggle]');
  nav?.addEventListener('click', () => {
    const open = document.querySelector('.site-header').classList.toggle('open');
    nav.setAttribute('aria-expanded', String(open));
    nav.setAttribute('aria-label', open ? 'Fechar menu' : 'Abrir menu');
  });
  const sidebar = document.querySelector('[data-sidebar-toggle]');
  sidebar?.addEventListener('click', () => {
    const shell = document.querySelector('#appShell');
    const mobile = matchMedia('(max-width:760px)').matches;
    const open = shell.classList.toggle(mobile ? 'mobile-open' : 'collapsed');
    sidebar.setAttribute('aria-expanded', String(mobile ? open : !open));
  });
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
    const participantView = !livePoll.dataset.loginUrl;
    const renderedRevision = Number(livePoll.dataset.revision);
    const setStatus = message => { livePoll.textContent = message; };
    const stopSync = (message, offerLogin = false) => {
      if (stopped) return;
      stopped = true;
      healthy = false;
      clearTimeout(reconnectTimer);
      clearInterval(heartbeatTimer);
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
      if ((document.hidden && !participantView) || stopped || pollInFlight) return;
      pollInFlight = true;
      try {
        const response = await fetch(livePoll.dataset.livePoll, {credentials: 'same-origin', cache: 'no-store'});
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
        if (!response.headers.get('content-type')?.includes('application/json')) throw new Error('Resposta inesperada');
        const state = await response.json();
        failures = 0;
        lastSync = Date.now();
        if (!healthy) setStatus('Conectado via HTTP · participação disponível');
        if (Number(state.revision) > renderedRevision) location.reload();
      } catch {
        failures += 1;
        if (failures > 1) setStatus('Sem conexão com o servidor. Verifique a rede e tente recarregar.');
      } finally {
        pollInFlight = false;
      }
    };
    const connect = () => {
      if (stopped || !livePoll.dataset.liveWs || !('WebSocket' in window) || socket) return;
      const scheme = location.protocol === 'https:' ? 'wss:' : 'ws:';
      socket = new WebSocket(`${scheme}//${location.host}${livePoll.dataset.liveWs}`);
      setStatus('Conectando em tempo real…');
      socket.onopen = () => {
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
          if (Number(message.revision) > renderedRevision) location.reload();
          if (message.type === 'presence.unavailable') setStatus('Presença temporariamente indisponível');
        } catch { setStatus('Evento inválido. Sincronizando por HTTP.'); poll(); }
      };
      socket.onclose = event => {
        socket = null;
        healthy = false;
        clearInterval(heartbeatTimer);
        if (stopped) return;
        if (event.code === 4403) {
          stopSync('Sua autenticação expirou ou o acesso foi revogado.', Boolean(livePoll.dataset.loginUrl));
          return;
        }
        setStatus('Reconectando em tempo real…');
        if (attempts < 8) {
          const delay = Math.min(30000, 1000 * 2 ** attempts) + Math.random() * 500;
          attempts += 1;
          reconnectTimer = setTimeout(connect, delay);
        } else poll();
      };
      socket.onerror = () => socket?.close();
    };
    connect();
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
  const deadline = document.querySelector('[data-live-deadline]');
  if (deadline) setInterval(() => {
    const remaining = Math.max(0, Math.ceil((Date.parse(deadline.dataset.liveDeadline) - Date.now()) / 1000));
    deadline.textContent = remaining ? `${remaining}s restantes` : 'Prazo atingido · aguardando processamento no servidor';
  }, 1000);
})();
