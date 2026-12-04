/* Camada pública independente. Não acessa Supabase nem as funções RPC. */
(() => {
  'use strict';
  const site = document.getElementById('lp-site');
  const operational = ['mv-operational-header','app','mv-operational-footer'].map(id => document.getElementById(id));
  const menu = document.getElementById('lp-menu');
  const nav = document.getElementById('lp-nav');
  const actions = site.querySelector('.lp-header-actions');
  const routes = new Set(['dashboard','platform','editor','join','host','stage','vote']);
  const sectionIds = {demo:'lp-demo',recursos:'lp-recursos',planos:'lp-planos',como:'lp-como'};
  const closeMenu = () => { menu.setAttribute('aria-expanded','false'); menu.setAttribute('aria-label','Abrir menu'); nav.classList.remove('lp-open'); actions.classList.remove('lp-open'); };
  function syncRoute() {
    const [view, section] = location.hash.slice(1).split('/');
    const isHome = !routes.has(view);
    site.hidden = !isHome;
    operational.forEach(el => { if(el) el.hidden = isHome; });
    document.body.classList.toggle('lp-home',isHome);
    closeMenu();
    if (isHome) requestAnimationFrame(() => {
      const id = view === 'home' && Object.hasOwn(sectionIds,section) ? sectionIds[section] : null;
      if (id) document.getElementById(id)?.scrollIntoView({block:'start'});
      else window.scrollTo(0,0);
    });
  }
  menu.addEventListener('click', () => {
    const open = menu.getAttribute('aria-expanded') !== 'true';
    menu.setAttribute('aria-expanded',String(open)); menu.setAttribute('aria-label',open?'Fechar menu':'Abrir menu');
    nav.classList.toggle('lp-open',open); actions.classList.toggle('lp-open',open);
  });
  site.addEventListener('keydown',e=>{if(e.key==='Escape'&&menu.getAttribute('aria-expanded')==='true'){closeMenu();menu.focus();}});
  site.addEventListener('click',e=>{const a=e.target.closest('a[href^="#"]');if(a&&a.hash===location.hash){syncRoute();}});
  let votes = [0,0,0,0];
  function renderDemo(){const total=votes.reduce((a,b)=>a+b,0);votes.forEach((v,i)=>{const pct=total?Math.round(v/total*100):0;site.querySelector(`[data-demo-pct="${i}"]`).textContent=pct+'%';site.querySelector(`[data-demo-bar="${i}"]`).style.width=pct+'%';});document.getElementById('lp-demo-total').textContent=`${total} voto${total===1?'':'s'} de exemplo`;}
  site.querySelectorAll('[data-demo-vote]').forEach(b=>b.addEventListener('click',()=>{votes[Number(b.dataset.demoVote)]++;renderDemo();}));
  document.getElementById('lp-reset').addEventListener('click',()=>{votes=[0,0,0,0];renderDemo();});
  // Adicione somente logomarcas de clientes verificados e autorizados.
  // Ex.: {name: 'Nome autorizado', src: 'assets/clientes/arquivo.webp'}.
  // A lista vazia mantém a seção completamente oculta.
  const approvedClients = [];
  const logos=document.getElementById('lp-logo-list');
  approvedClients.forEach(c=>{const img=document.createElement('img');img.src=c.src;img.alt=c.name;img.loading='lazy';logos.append(img);});
  document.getElementById('lp-social').hidden = !approvedClients.length;
  window.addEventListener('hashchange',syncRoute);
  syncRoute();
})();
