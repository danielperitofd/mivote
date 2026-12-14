/* Local illustration: never sends requests or persists answers. */
(function (root) {
  'use strict';
  const questions = Object.freeze([
    { text: 'O que torna uma apresentação interativa?', choices: ['Só mostrar slides', 'Ouvir e envolver o público', 'Falar sem pausas', 'Ler a tela'], correct: 1 },
    { text: 'Como alguém entra em uma sessão MiVote?', choices: ['Por PIN ou QR Code', 'Com cartão de crédito', 'Com conta obrigatória', 'Por convite impresso'], correct: 0 },
    { text: 'O que o Quiz mostra ao final?', choices: ['Apenas o título', 'Um arquivo vazio', 'Pontuação e ranking', 'Uma nova senha'], correct: 2 },
  ]);
  function newGame() { return { index: 0, score: 0, selected: null, finished: false }; }
  function answer(state, choice) {
    if (state.finished || state.selected !== null || !Number.isInteger(choice) || choice < 0 || choice > 3) return state;
    return { ...state, selected: choice, score: state.score + (choice === questions[state.index].correct ? 1000 : 0) };
  }
  function advance(state) {
    if (state.selected === null || state.finished) return state;
    return state.index === questions.length - 1
      ? { ...state, finished: true }
      : { ...state, index: state.index + 1, selected: null };
  }
  if (typeof module !== 'undefined' && module.exports) module.exports = { questions, newGame, answer, advance };
  if (!root.document) return;
  const priceControls = root.document.querySelector('[data-price-controls]');
  if (priceControls) {
    const currency = priceControls.querySelector('[data-price-currency]');
    const period = priceControls.querySelector('[data-price-period]');
    const entries = [...root.document.querySelectorAll('[data-price-entry]')];
    const syncPrices = () => {
      [...currency.options].forEach(option => {
        option.disabled = !entries.some(entry => entry.dataset.currency === option.value);
      });
      if (currency.selectedOptions[0]?.disabled) currency.value = [...currency.options].find(option => !option.disabled)?.value || 'BRL';
      [...period.options].forEach(option => {
        option.disabled = !entries.some(entry => entry.dataset.currency === currency.value && entry.dataset.period === option.value);
      });
      if (period.selectedOptions[0]?.disabled) period.value = [...period.options].find(option => !option.disabled)?.value || 'month';
      entries.forEach(entry => {
        entry.hidden = entry.dataset.currency !== currency.value || entry.dataset.period !== period.value;
      });
      root.document.querySelectorAll('[data-price-display]').forEach(display => {
        const missing = display.querySelector('[data-price-missing]');
        if (missing) missing.hidden = [...display.querySelectorAll('[data-price-entry]')].some(entry => !entry.hidden);
      });
    };
    currency.addEventListener('change', syncPrices);
    period.addEventListener('change', syncPrices);
    syncPrices();
  }
  const host = root.document.querySelector('[data-try-mivote]');
  if (!host) return;
  let state = newGame();
  const title = host.querySelector('[data-try-title]');
  const progress = host.querySelector('[data-try-progress]');
  const choices = host.querySelector('[data-try-choices]');
  const feedback = host.querySelector('[data-try-feedback]');
  const next = host.querySelector('[data-try-next]');
  const restart = host.querySelector('[data-try-restart]');
  function render() {
    if (state.finished) {
      title.textContent = 'Fim da demonstração!';
      progress.textContent = '3 / 3';
      choices.replaceChildren();
      feedback.textContent = 'Você fez ' + state.score.toLocaleString('pt-BR') + ' de 3.000 pontos. Esta experiência é local e não registra respostas.';
      next.hidden = true;
      restart.hidden = false;
      return;
    }
    const current = questions[state.index];
    title.textContent = current.text;
    progress.textContent = (state.index + 1) + ' / ' + questions.length;
    choices.replaceChildren();
    current.choices.forEach((label, index) => {
      const button = root.document.createElement('button');
      button.type = 'button';
      button.className = 'landing-try-choice';
      button.textContent = String.fromCharCode(65 + index) + ' · ' + label;
      button.disabled = state.selected !== null;
      if (state.selected !== null) {
        if (index === current.correct) button.classList.add('is-correct');
        if (index === state.selected && index !== current.correct) button.classList.add('is-incorrect');
      }
      button.addEventListener('click', () => { state = answer(state, index); render(); });
      choices.append(button);
    });
    feedback.textContent = state.selected === null ? 'Escolha uma alternativa.' :
      state.selected === current.correct ? 'Correto! +1.000 pontos.' : 'Ainda não. A resposta correta está destacada.';
    next.hidden = state.selected === null;
    next.textContent = state.index === questions.length - 1 ? 'Ver resultado' : 'Próxima pergunta';
    restart.hidden = true;
  }
  next.addEventListener('click', () => { state = advance(state); render(); });
  restart.addEventListener('click', () => { state = newGame(); render(); });
  render();
})(typeof window === 'undefined' ? globalThis : window);
