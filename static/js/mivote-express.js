(() => {
  "use strict";
  const byId = (id) => document.getElementById(id);
  const output = byId("express-prompt");
  if (!output) return;
  const number = (id, low, high) => Math.min(high, Math.max(low, Number.parseInt(byId(id).value, 10) || low));
  const generate = () => {
    const mode = byId("express-mode").value;
    const count = number("express-count", 1, 100);
    const choices = number("express-choices", 2, 6);
    const theme = byId("express-theme").value.trim() || "[informe o tema]";
    const audience = byId("express-audience").value.trim() || "[informe o público-alvo]";
    const key = mode === "QUIZ" && byId("express-answer-key").checked;
    byId("express-answer-key").disabled = mode !== "QUIZ";
    output.value = [
      `Crie ${count} perguntas para ${audience} sobre ${theme}, com complexidade ${byId("express-complexity").value.toLowerCase()}.`,
      `A resposta deve ser exclusivamente texto simples no formato MIVOTE-IMPORT-V1, sem Markdown, código ou explicações adicionais.`,
      `Use exatamente este cabeçalho: MIVOTE-IMPORT-V1, MODE: ${mode}, TITLE: [título], DESCRIPTION: [descrição].`,
      `Para cada pergunta use ---QUESTION---, TEXT: [enunciado], exatamente ${choices} linhas CHOICE: [alternativa] e ---END---.`,
      key ? "Inclua CORRECT: N em cada pergunta, com N de 1 até o número de alternativas; apenas uma correta." : "Não inclua CORRECT: em nenhuma pergunta.",
      "Use uma linha por campo, numeração de CORRECT começando em 1, no máximo 120 caracteres por alternativa e 240 por pergunta.",
      byId("express-docs-only").checked ? "Use EXCLUSIVAMENTE os documentos que fornecerei à ferramenta. Se eles não trouxerem informação suficiente, solicite mais documentos; não invente fatos." : "Evite fatos inventados e revise a precisão das perguntas.",
      "Revise a saída antes de importá-la no MiVote."
    ].join("\n\n");
    byId("express-copy-feedback").textContent = "Prompt gerado localmente.";
  };
  byId("express-generate").addEventListener("click", generate);
  byId("express-mode").addEventListener("change", generate);
  byId("express-copy").addEventListener("click", async () => {
    try {
      if (navigator.clipboard?.writeText) await navigator.clipboard.writeText(output.value);
      else { output.focus(); output.select(); if (!document.execCommand("copy")) throw new Error("copy failed"); }
      byId("express-copy-feedback").textContent = "Prompt copiado. Cole na ferramenta de IA escolhida.";
    } catch (_) {
      byId("express-copy-feedback").textContent = "Cópia indisponível neste navegador. Selecione o prompt e copie manualmente.";
    }
  });
  generate();
})();
