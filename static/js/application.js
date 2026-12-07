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
})();
