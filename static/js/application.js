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
    const poll = async () => {
      if (document.hidden) return;
      try {
        const response = await fetch(livePoll.dataset.livePoll, {credentials: 'same-origin', cache: 'no-store'});
        if (!response.ok) throw new Error('Consulta indisponível');
        const state = await response.json();
        failures = 0;
        livePoll.textContent = '';
        if (String(state.revision) !== livePoll.dataset.revision) location.reload();
      } catch {
        failures += 1;
        livePoll.textContent = failures > 1 ? 'Atualização indisponível. Tente recarregar a página.' : '';
      }
    };
    setInterval(poll, 5000);
  }
})();
