/* MiVote 3.0: comportamento local de protótipo. Sem autenticação, rede ou dados reais. */
(() => {
  const $ = (s, root = document) => root.querySelector(s);
  const $$ = (s, root = document) => [...root.querySelectorAll(s)];
  const page = document.body.dataset.page;
  const toast = (message) => {
    const node = $('#toast'); if (!node) return;
    node.textContent = message; node.hidden = false;
    clearTimeout(toast.timer); toast.timer = setTimeout(() => node.hidden = true, 4500);
  };
  const modal = $('#modalBackdrop');
  let previousFocus;
  function closeModal() { if (!modal) return; modal.hidden = true; document.body.style.overflow = ''; previousFocus?.focus(); }
  function openModal(title, body, onConfirm) {
    if (!modal) return;
    previousFocus = document.activeElement;
    $('#modalTitle').textContent = title;
    $('#modalBody').textContent = body;
    const confirm = $('#modalConfirm');
    confirm.onclick = () => { closeModal(); onConfirm?.(); };
    modal.hidden = false; document.body.style.overflow = 'hidden';
    $('[data-modal-close]', modal).focus();
  }
  $$('[data-modal-title]').forEach(button => button.addEventListener('click', () => openModal(button.dataset.modalTitle, button.dataset.modalBody)));
  $$('[data-modal-close]').forEach(button => button.addEventListener('click', closeModal));
  modal?.addEventListener('click', event => { if (event.target === modal) closeModal(); });
  document.addEventListener('keydown', event => {
    if (event.key === 'Escape') closeModal();
    const userMenu = $('#dashUserMenu');
    if (event.key === 'Escape' && userMenu && !userMenu.hidden) {
      userMenu.hidden = true;
      $('#dashUserButton').setAttribute('aria-expanded', 'false');
      $('#dashUserButton').focus();
    }
    if (event.key === 'Tab' && modal && !modal.hidden) {
      const controls = $$('button, a, input, select, textarea', modal).filter(el => !el.disabled);
      if (!controls.length) return;
      if (event.shiftKey && document.activeElement === controls[0]) { event.preventDefault(); controls.at(-1).focus(); }
      else if (!event.shiftKey && document.activeElement === controls.at(-1)) { event.preventDefault(); controls[0].focus(); }
    }
  });
  const navToggle = $('[data-nav-toggle]');
  navToggle?.addEventListener('click', () => {
    const open = $('.site-header').classList.toggle('open');
    navToggle.setAttribute('aria-expanded', String(open));
    navToggle.setAttribute('aria-label', open ? 'Fechar menu' : 'Abrir menu');
  });
  $$('.site-header .nav-links a, .site-header .nav-actions a').forEach(link => link.addEventListener('click', () => {
    $('.site-header')?.classList.remove('open'); navToggle?.setAttribute('aria-expanded', 'false');
  }));
  const sidebarToggle = $('[data-sidebar-toggle]');
  sidebarToggle?.addEventListener('click', () => {
    const shell = $('#appShell');
    if (matchMedia('(max-width:760px)').matches) {
      const open = shell.classList.toggle('mobile-open');
      sidebarToggle.setAttribute('aria-expanded', String(open));
    } else {
      const collapsed = shell.classList.toggle('collapsed');
      sidebarToggle.setAttribute('aria-expanded', String(!collapsed));
    }
  });
  const dashUserButton = $('#dashUserButton');
  const dashUserMenu = $('#dashUserMenu');
  dashUserButton?.addEventListener('click', () => {
    const open = dashUserMenu.hidden;
    dashUserMenu.hidden = !open;
    dashUserButton.setAttribute('aria-expanded', String(open));
  });
  document.addEventListener('click', event => {
    if (dashUserMenu && !dashUserMenu.hidden && !event.target.closest('.dash-user')) {
      dashUserMenu.hidden = true;
      dashUserButton.setAttribute('aria-expanded', 'false');
    }
  });
  dashUserButton?.addEventListener('keydown', event => {
    if (event.key === 'ArrowDown') {
      event.preventDefault();
      dashUserMenu.hidden = false;
      dashUserButton.setAttribute('aria-expanded', 'true');
      $('a, button', dashUserMenu)?.focus();
    }
  });

  const sampleQuestions = [
    {title:'Qual tema deve abrir nossa próxima conversa?', options:['Inovação e tecnologia','Colaboração','Sustentabilidade']},
    {title:'Como você prefere participar?', options:['Perguntas ao vivo','Discussão em grupos','Enquete rápida']},
    {title:'Qual o próximo passo mais importante?', options:['Compartilhar ideias','Definir prioridades','Agendar outra conversa']}
  ];
  if (page === 'editor') {
    const stored = sessionStorage.getItem('mivote-demo-questions');
    let questions;
    try { questions = stored ? JSON.parse(stored) : null; } catch { questions = null; }
    if (!Array.isArray(questions) || !questions.length || questions.some(q => !q || !Array.isArray(q.options))) {
      questions = [structuredClone(sampleQuestions[0])];
    }
    let selectedQuestion = 0;
    const nav = $('#questionNav');
    const work = $('#questionEditor');
    const make = (tag, cls, value) => {
      const el = document.createElement(tag);
      if (cls) el.className = cls;
      if (value != null) el.textContent = value;
      return el;
    };
    function updatePreview() {
      const question = questions[selectedQuestion];
      $('#editorPreviewTitle').textContent = question.title.trim() || 'Escreva sua pergunta';
      $('#previewQuestionNumber').textContent = `Pergunta ${String(selectedQuestion + 1).padStart(2,'0')} de ${String(questions.length).padStart(2,'0')}`;
      $('#activeQuestionNumber').textContent = String(selectedQuestion + 1).padStart(2,'0');
      $('#previewProgress').style.width = `${Math.round((selectedQuestion + 1) / questions.length * 100)}%`;
      const options = $('#editorPreviewOptions'); options.replaceChildren();
      question.options.forEach(option => options.append(make('div','phone-option',option.trim() || 'Nova alternativa')));
      $('#editorHeading').textContent = $('#presentationTitle').value.trim() || 'Apresentação sem título';
    }
    function renderNav() {
      nav.replaceChildren();
      $('#questionCount').textContent = String(questions.length);
      questions.forEach((question, index) => {
        const item = make('button','editor-question-item');
        item.type = 'button'; item.setAttribute('role','listitem');
        item.setAttribute('aria-current',String(index === selectedQuestion));
        item.setAttribute('aria-label',`Selecionar pergunta ${index + 1}: ${question.title || 'Sem título'}`);
        const number = make('span','number',String(index + 1).padStart(2,'0'));
        const copy = make('span');
        copy.append(make('strong','',question.title.trim() || 'Pergunta sem título'),make('small','',`${question.options.length} alternativas · escolha única`));
        item.append(number,copy);
        item.addEventListener('click', () => { selectedQuestion = index; render(); });
        nav.append(item);
      });
    }
    function makeField(label,value,onInput,maxLength) {
      const field = make('div','field');
      const id = `editor-field-${Math.random().toString(36).slice(2)}`;
      const lab = make('label','',label); lab.htmlFor = id;
      const input = document.createElement('input'); input.id = id; input.value = value; input.maxLength = maxLength;
      input.addEventListener('input', () => onInput(input.value));
      field.append(lab,input); return field;
    }
    function renderWork() {
      work.replaceChildren();
      const question = questions[selectedQuestion];
      const head = make('div','editor-question-head');
      head.append(make('h3','',`Pergunta ${selectedQuestion + 1}`));
      const remove = make('button','', 'Remover pergunta'); remove.type = 'button'; remove.disabled = questions.length === 1;
      remove.addEventListener('click', () => {
        questions.splice(selectedQuestion,1);
        selectedQuestion = Math.min(selectedQuestion,questions.length - 1);
        render(); toast('Pergunta removida da demonstração.');
      });
      head.append(remove); work.append(head);
      work.append(makeField('Enunciado',question.title,value => {
        question.title = value;
        updatePreview(); renderNav();
      },240));
      work.append(make('div','eyebrow','Alternativas'));
      const choices = make('div','editor-choice-list');
      question.options.forEach((option,index) => {
        const row = make('div','editor-choice-row');
        row.append(make('span','editor-choice-letter',String.fromCharCode(65 + index)));
        row.append(makeField(`Alternativa ${index + 1}`,option,value => {
          question.options[index] = value; updatePreview();
        },120));
        const removeOption = make('button','editor-choice-remove','×'); removeOption.type = 'button';
        removeOption.disabled = question.options.length <= 2;
        removeOption.setAttribute('aria-label',`Remover alternativa ${index + 1}`);
        removeOption.addEventListener('click', () => { question.options.splice(index,1); render(); });
        row.append(removeOption); choices.append(row);
      });
      work.append(choices);
      const addOption = make('button','btn btn-secondary editor-add-choice','+ Adicionar alternativa');
      addOption.type = 'button'; addOption.disabled = question.options.length >= 6;
      addOption.addEventListener('click', () => { question.options.push(''); render(); });
      work.append(addOption);
    }
    function render() { renderNav(); renderWork(); updatePreview(); }
    $('#presentationTitle').addEventListener('input', updatePreview);
    $('#addQuestion').addEventListener('click', () => {
      if (questions.length >= 10) return toast('Limite demonstrativo de 10 perguntas.');
      questions.push({title:'Nova pergunta',options:['Alternativa A','Alternativa B']});
      selectedQuestion = questions.length - 1; render();
      nav.lastElementChild?.scrollIntoView({behavior:'smooth',block:'nearest'});
      toast('Nova pergunta adicionada.');
    });
    $('#saveDraft').addEventListener('click', () => {
      if (!$('#presentationTitle').value.trim()) return toast('Informe o título da apresentação.');
      if (questions.some(q => !q.title.trim() || q.options.some(o => !o.trim()))) return toast('Preencha os enunciados e alternativas antes de salvar.');
      sessionStorage.setItem('mivote-demo-questions',JSON.stringify(questions));
      toast('Rascunho salvo apenas nesta aba.');
    });
    render();
  }

  if (page === 'live') {
    let phase = 'lobby', index = 0, countdown = 8, timer, elapsed = 0, clock, responseClock, answered = 0;
    let questions;
    try { questions = JSON.parse(sessionStorage.getItem('mivote-demo-questions') || 'null'); } catch { questions = null; }
    if (!Array.isArray(questions) || !questions.length) questions = sampleQuestions;
    const status = $('#liveStatus'), title = $('#stageTitle'), hint = $('#stageHint'), primary = $('#livePrimary'), next = $('#liveNext');
    const draw = () => {
      const chart = $('#stageChart'); chart.replaceChildren();
      const options = questions[index]?.options || sampleQuestions[0].options;
      options.forEach((option,i) => {
        const row = document.createElement('div'); row.className = 'chart-row';
        const label = document.createElement('span'); label.textContent = option;
        const track = document.createElement('div'); track.className = 'bar-track';
        const fill = document.createElement('div'); fill.className = 'bar-fill'; fill.style.width = `${[57,29,14,8,4,2][i]}%`; track.append(fill);
        const value = document.createElement('strong'); value.textContent = `${[57,29,14,8,4,2][i]}%`;
        row.append(label,track,value); chart.append(row);
      });
    };
    function stopTimer() { clearInterval(timer); timer = undefined; $('#smartCountdown').hidden = true; }
    function stopClock() { clearInterval(clock); clearInterval(responseClock); clock = undefined; responseClock = undefined; }
    function startResponses() { clearInterval(responseClock); answered = 0; responseClock = setInterval(() => { if (phase !== 'open' || answered >= 12) return; answered = Math.min(12,answered + 1); $('#liveAnswered').textContent = String(answered); },1200); }
    function startClock() { stopClock(); clock = setInterval(() => { elapsed++; $('#liveTimer').textContent = `${String(Math.floor(elapsed/60)).padStart(2,'0')}:${String(elapsed%60).padStart(2,'0')}`; },1000); }
    function render() {
      status.textContent = ({lobby:'Sala de espera · demo',open:`Pergunta ${index+1} aberta · demo`,results:'Resultados · demo',ended:'Sessão encerrada · demo'})[phase];
      title.textContent = phase === 'lobby' ? 'Pronto para começar?' : phase === 'ended' ? 'Obrigado por participar.' : questions[index]?.title || 'Pergunta demonstrativa';
      hint.textContent = ({lobby:'Compartilhe o PIN e convide o público a entrar.',open:'Aguardando respostas demonstrativas…',results:'Resultados fictícios revelados. Avance quando quiser.',ended:'A sessão local foi encerrada.'})[phase];
      $('#livePhaseText').textContent = ({lobby:'Participantes podem entrar no lobby demonstrativo.',open:'Pergunta aberta para votação simulada.',results:'Resultado fictício visível na prévia.',ended:'Reinicie para experimentar novamente.'})[phase];
      $('#stageKicker').textContent = phase === 'lobby' ? 'Conversa de boas-vindas' : `Pergunta ${index+1} de ${questions.length} · escolha única`;
      $('#liveProgress').textContent = `${phase === 'lobby' ? 0 : index + 1} / ${questions.length}`;
      $('#liveAnswered').textContent = String(phase === 'lobby' ? 0 : answered);
      primary.textContent = ({lobby:'Iniciar pergunta',open:'Revelar resultados',results:'Encerrar sessão',ended:'Reiniciar sessão'})[phase];
      next.disabled = phase !== 'results' || index >= questions.length - 1;
      $('#stageChart').hidden = phase !== 'results'; if (phase === 'results') draw();
    }
    function startSmart() {
      stopTimer(); if (!$('#smartToggle').checked || phase !== 'open') return;
      countdown = 8; $('#smartCountdown').hidden = false; $('#smartCountdown').textContent = `${countdown} s`;
      timer = setInterval(() => { countdown--; $('#smartCountdown').textContent = `${countdown} s`; if (countdown <= 0) { stopTimer(); clearInterval(responseClock); phase = 'results'; render(); toast('SmartFlow demonstrativo revelou resultados.'); } },1000);
    }
    primary.addEventListener('click', () => {
      if (phase === 'lobby') { phase = 'open'; startClock(); startResponses(); startSmart(); }
      else if (phase === 'open') { stopTimer(); clearInterval(responseClock); phase = 'results'; }
      else if (phase === 'results') { openModal('Encerrar sessão?', 'Esta ação encerra somente a simulação local.', () => { phase = 'ended'; stopClock(); render(); }); return; }
      else { phase = 'lobby'; index = 0; answered = 0; elapsed = 0; $('#liveTimer').textContent = '00:00'; }
      render();
    });
    next.addEventListener('click', () => { if (phase !== 'results' || index >= questions.length - 1) return; index++; phase = 'open'; startResponses(); startSmart(); render(); });
    $('#liveReset').addEventListener('click', () => { stopTimer(); stopClock(); phase = 'lobby'; index = 0; answered = 0; elapsed = 0; $('#liveTimer').textContent = '00:00'; render(); toast('Demonstração reiniciada.'); });
    $('#smartToggle').addEventListener('change', () => { if (phase === 'open') startSmart(); else stopTimer(); });
    $('#copyPin').addEventListener('click', () => { if (navigator.clipboard?.writeText) navigator.clipboard.writeText('482913').then(() => toast('PIN demonstrativo copiado.')).catch(() => toast('PIN demonstrativo: 482913')); else toast('PIN demonstrativo: 482913'); });
    render();
  }

  if (page === 'stage') {
    const title = $('#projectedTitle'), hint = $('#projectedHint'), chart = $('#projectedChart');
    let state = 0;
    function renderStage() {
      title.textContent = ['Pronto para começar?','Qual tema deve abrir nossa próxima conversa?','Resultados demonstrativos'][state];
      hint.textContent = ['Entre pelo PIN e participe da conversa.','Escolha uma alternativa no dispositivo do participante.','Valores ilustrativos; nenhuma resposta real é exibida.'][state];
      chart.replaceChildren();
      if (state === 2) [['Inovação',50],['Colaboração',33],['Sustentabilidade',17]].forEach(([name,value]) => {
        const row = document.createElement('div'); row.className = 'chart-row';
        const label = document.createElement('span'); label.textContent = name;
        const track = document.createElement('div'); track.className = 'bar-track';
        const fill = document.createElement('div'); fill.className = 'bar-fill'; fill.style.width = `${value}%`; track.append(fill);
        const number = document.createElement('strong'); number.textContent = `${value}%`; row.append(label,track,number); chart.append(row);
      });
    }
    document.addEventListener('keydown', event => { if (event.key === 'ArrowRight') { state = (state+1)%3; renderStage(); } });
    renderStage();
  }

  if (page === 'participant') {
    const card = $('#participantCard'); let selected = -1, step = 'entry', displayName = '';
    const sample = sampleQuestions[0];
    const button = (text, cls = 'btn') => { const el = document.createElement('button'); el.className = cls; el.type = 'button'; el.textContent = text; return el; };
    const paragraph = text => { const p = document.createElement('p'); p.textContent = text; return p; };
    function join(pin) { if (pin !== '482913') return toast('PIN inválido nesta demonstração. Use 482913.'); step = 'identify'; render(); }
    function render() {
      card.replaceChildren();
      const label = document.createElement('div'); label.className = 'participant-step'; label.innerHTML = '<strong>MiVote</strong><span> / Sessão demonstrativa · PIN 482913</span>'; card.append(label);
      const h = document.createElement('h1'); card.append(h);
      if (step === 'identify') {
        h.textContent = 'Como prefere aparecer?'; card.append(paragraph('Seu nome é opcional nesta demonstração. Você pode continuar sem se identificar.'));
        const wrap = document.createElement('div'); wrap.className = 'field participant-identify';
        const lab = document.createElement('label'); lab.htmlFor = 'optionalName'; lab.textContent = 'Nome ou apelido (opcional)';
        const input = document.createElement('input'); input.id = 'optionalName'; input.maxLength = 40; input.placeholder = 'Ex.: Ana'; input.value = displayName; wrap.append(lab,input); card.append(wrap);
        const next = button('Continuar para a sala →'); next.onclick = () => { displayName = input.value.trim(); step = 'lobby'; render(); }; card.append(next);
      } else if (step === 'lobby') {
        h.textContent = 'Você está na sala.'; card.append(paragraph(displayName ? `${displayName}, aguarde o início da pergunta.` : 'Aguarde o início da pergunta.'));
        const note = document.createElement('div'); note.className = 'participant-wait'; note.append(paragraph('Sala de espera demonstrativa. A abertura não é sincronizada com a tela do apresentador.')); card.append(note);
        const start = button('Simular início da pergunta →'); start.onclick = () => { step = 'question'; render(); }; card.append(start);
      } else if (step === 'question') {
        const meta = document.createElement('div'); meta.className = 'participant-step'; meta.textContent = 'Pergunta 1 de 3 · escolha única'; card.append(meta);
        h.textContent = sample.title; card.append(paragraph('Selecione uma alternativa e confirme.'));
        const progress = document.createElement('div'); progress.className = 'progress'; progress.innerHTML = '<span style="width:33%"></span>'; card.append(progress);
        sample.options.forEach((option,i) => { const choice = document.createElement('button'); choice.type = 'button'; choice.className = 'choice-button'; choice.setAttribute('aria-pressed',String(i === selected));
          const circle = document.createElement('span'); circle.className = 'choice-circle'; circle.setAttribute('aria-hidden','true'); choice.append(circle,document.createTextNode(option));
          choice.onclick = () => { selected = i; render(); }; card.append(choice); });
        const vote = button('Confirmar resposta'); vote.disabled = selected < 0; vote.style.marginTop = '18px'; vote.onclick = () => openModal('Confirmar resposta?', `Você escolheu “${sample.options[selected]}”. Esta é uma simulação local.`, () => { step = 'confirmed'; render(); }); card.append(vote);
      } else if (step === 'confirmed') {
        h.textContent = 'Resposta confirmada.'; card.append(paragraph(`Escolha simulada: ${sample.options[selected]}. Nenhum voto foi enviado ao servidor.`));
        const note = document.createElement('div'); note.className = 'participant-wait'; note.append(paragraph('Aguardando os outros participantes na demonstração.')); card.append(note);
        const show = button('Ver resultado demonstrativo →'); show.onclick = () => { step = 'results'; render(); }; card.append(show);
      } else if (step === 'results') {
        h.textContent = 'Veja as respostas.'; card.append(paragraph('Resultado fictício da primeira pergunta.'));
        [['Inovação e tecnologia','50%'],['Colaboração','33%'],['Sustentabilidade','17%']].forEach(([name,value]) => {
          const row = document.createElement('div'); row.className = 'participant-result-row';
          const a = document.createElement('span'); a.textContent = name; const b = document.createElement('strong'); b.textContent = value; row.append(a,b); card.append(row);
        });
        const end = button('Encerrar participação →'); end.style.marginTop = '20px'; end.onclick = () => { step = 'ended'; render(); }; card.append(end);
      } else {
        h.textContent = 'Obrigado por participar!'; card.append(paragraph('A sessão demonstrativa terminou. Toda voz transforma.'));
        const again = button('Recomeçar simulação'); again.onclick = () => { step = 'lobby'; selected = -1; render(); }; card.append(again);
        const link = document.createElement('a'); link.href = 'results.html'; link.className = 'link'; link.textContent = 'Ver relatório visual →'; link.style.display = 'block'; link.style.marginTop = '20px'; card.append(link);
      }
      const footnote = paragraph('Protótipo local · sem sincronização, cadastro ou voto real.'); footnote.className = 'participant-footnote'; card.append(footnote);
    }
    $('#pinForm')?.addEventListener('submit', event => { event.preventDefault(); join($('#pinInput').value.trim()); });
    const pin = new URLSearchParams(location.search).get('pin'); if (pin) $('#pinInput').value = pin;
  }

  if (page === 'pricing') {
    $$('[data-billing]').forEach(button => button.addEventListener('click', () => {
      $$('[data-billing]').forEach(other => { other.classList.toggle('active',other === button); other.setAttribute('aria-pressed',String(other === button)); });
      $$('[data-price-cycle]').forEach(node => node.textContent = `Referência ${button.dataset.billing === 'annual' ? 'anual' : 'mensal'} provisória`);
      toast('Periodicidade alterada apenas na visualização demonstrativa.');
    }));
  }
  if (page === 'results') {
    const data = [
      {title:'Qual tema deve abrir nossa próxima conversa?',eligible:48,items:[['Inovação e tecnologia',18],['Colaboração',12],['Sustentabilidade',6]]},
      {title:'Como você prefere participar?',eligible:48,items:[['Perguntas ao vivo',17],['Discussão em grupos',11],['Enquete rápida',8]]}
    ];
    let selected = 0;
    function currentRow() {
      const secondPresentation = $('#resultPresentation').selectedIndex === 1;
      const secondSession = $('#resultSession').selectedIndex === 1;
      const source = data[selected];
      const factor = secondPresentation ? 0.75 : secondSession ? 0.67 : 1;
      return {
        title: secondPresentation ? `Avaliação de encontro · ${source.title}` : source.title,
        eligible: secondPresentation ? 40 : secondSession ? 32 : source.eligible,
        items: source.items.map(([name,value]) => [name,Math.max(1,Math.round(value*factor))])
      };
    }
    function render() {
      const row = currentRow(),total = row.items.reduce((sum,item) => sum + item[1],0);
      $('#chartTitle').textContent = row.title;
      $('#resultTotal').textContent = String(total);
      $('#resultEligible').textContent = String(row.eligible);
      $('#resultRate').textContent = `${Math.round(total/row.eligible*100)}%`;
      $('#resultFilterNote').textContent = `Fonte: ${$('#resultSession').value} · escolha única · valores ilustrativos.`;
      const lead = row.items.reduce((best,item) => item[1] > best[1] ? item : best,row.items[0]);
      $('#resultInsight').textContent = `A alternativa mais escolhida neste exemplo é “${lead[0]}”.`;
      const chart = $('#resultChart'),body = $('#resultTableBody'); chart.replaceChildren(); body.replaceChildren();
      row.items.forEach(([name,value]) => {
        const pct = Math.round(value/total*100);
        const bar = document.createElement('div'); bar.className = 'chart-row';
        const label = document.createElement('span'); label.textContent = name;
        const track = document.createElement('div'); track.className = 'bar-track';
        const fill = document.createElement('div'); fill.className = 'bar-fill'; fill.style.width = `${pct}%`; track.append(fill);
        const count = document.createElement('strong'); count.textContent = $('#resultView').selectedIndex === 1 ? `${pct}%` : `${value} · ${pct}%`; bar.append(label,track,count); chart.append(bar);
        const tr = document.createElement('tr'); [name,String(value),`${pct}%`].forEach(text => { const td = document.createElement('td'); td.textContent = text; tr.append(td); }); body.append(tr);
      });
    }
    $('#resultQuestion').addEventListener('change',event => { selected = Number(event.target.value); render(); });
    ['resultPresentation','resultSession','resultView'].forEach(id => $('#'+id).addEventListener('change',() => { render(); toast('Filtro demonstrativo atualizado.'); }));
    $('#exportDemo').addEventListener('click', () => {
      const row = currentRow(),total = row.items.reduce((sum,item) => sum + item[1],0);
      const csv = '\ufeffAlternativa;Respostas;Percentual\r\n'+row.items.map(([name,value]) => `${name};${value};${Math.round(value/total*100)}%`).join('\r\n')+'\r\n';
      const url = URL.createObjectURL(new Blob([csv],{type:'text/csv;charset=utf-8'}));
      const link = document.createElement('a'); link.href = url; link.download = 'mivote-demonstracao.csv'; link.click(); setTimeout(() => URL.revokeObjectURL(url),1000);
      toast('CSV demonstrativo baixado.');
    });
    render();
  }

})();
