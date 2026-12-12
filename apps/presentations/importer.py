"""Strict, reusable parser for the MIVOTE-IMPORT-V1 text interchange format."""
from dataclasses import dataclass

from django.core.exceptions import ValidationError

MAX_SOURCE_BYTES = 256 * 1024
MAX_QUESTIONS = 100


@dataclass(frozen=True)
class ImportedQuestion:
    text: str
    choices: tuple[str, ...]
    correct: int | None


@dataclass(frozen=True)
class ImportedPresentation:
    mode: str
    title: str
    description: str
    questions: tuple[ImportedQuestion, ...]

    @property
    def pending_count(self):
        return sum(question.correct is None for question in self.questions) if self.mode == "QUIZ" else 0


def parse_import(source: str) -> ImportedPresentation:
    if not isinstance(source, str) or len(source.encode("utf-8")) > MAX_SOURCE_BYTES:
        raise ValidationError("O texto excede 256 KiB.")
    lines = [(number, text.strip()) for number, text in enumerate(source.lstrip("\ufeff").splitlines(), 1) if text.strip()]
    if not lines or lines[0][1] != "MIVOTE-IMPORT-V1":
        raise ValidationError("A primeira linha deve ser MIVOTE-IMPORT-V1.")
    metadata = {}
    questions = []
    block = None
    for number, line in lines[1:]:
        if line == "---QUESTION---":
            if block is not None:
                raise ValidationError(f"Linha {number}: feche a pergunta anterior com ---END---.")
            block = {"choices": [], "line": number, "number": len(questions) + 1}
            continue
        if line == "---END---":
            if block is None:
                raise ValidationError(f"Linha {number}: ---END--- sem pergunta aberta.")
            if not block.get("text"):
                raise ValidationError(f"Pergunta da linha {block['line']} (nº {block['number']}): informe TEXT.")
            if not 2 <= len(block["choices"]) <= 6:
                raise ValidationError(f"Pergunta da linha {block['line']} (nº {block['number']}): use de 2 a 6 alternativas CHOICE.")
            correct = block.get("correct")
            if correct is not None and not 1 <= correct <= len(block["choices"]):
                raise ValidationError(f"Pergunta da linha {block['line']} (nº {block['number']}): CORRECT deve indicar uma alternativa existente.")
            if metadata.get("MODE") == "SURVEY" and correct is not None:
                raise ValidationError(f"Pergunta da linha {block['line']} (nº {block['number']}): Enquete não aceita CORRECT.")
            questions.append(ImportedQuestion(block["text"], tuple(block["choices"]), correct))
            if len(questions) > MAX_QUESTIONS:
                raise ValidationError(f"Importe no máximo {MAX_QUESTIONS} perguntas por vez.")
            block = None
            continue
        if ":" not in line:
            context = f"pergunta {block['number']}" if block else "cabeçalho"
            raise ValidationError(f"Linha {number}, {context}: campo desconhecido ou sem dois-pontos.")
        key, value = (part.strip() for part in line.split(":", 1))
        if block is None:
            if questions or key not in {"MODE", "TITLE", "DESCRIPTION"} or key in metadata:
                raise ValidationError(f"Linha {number}: metadado desconhecido, repetido ou fora do cabeçalho.")
            metadata[key] = value
            continue
        if key == "CHOICE":
            if not value or len(value) > 120:
                raise ValidationError(f"Linha {number}, pergunta {block["number"]}: CHOICE deve ter de 1 a 120 caracteres.")
            block["choices"].append(value)
        elif key == "TEXT" and "text" not in block:
            if not value or len(value) > 240:
                raise ValidationError(f"Linha {number}, pergunta {block["number"]}: TEXT deve ter de 1 a 240 caracteres.")
            block["text"] = value
        elif key == "CORRECT" and "correct" not in block:
            if not value.isascii() or not value.isdecimal() or len(value) > 2:
                raise ValidationError(f"Linha {number}, pergunta {block["number"]}: CORRECT deve ser um número de alternativa.")
            block["correct"] = int(value)
        else:
            raise ValidationError(f"Linha {number}, pergunta {block["number"]}: campo de pergunta desconhecido ou repetido.")
    if block is not None:
        raise ValidationError(f"Pergunta da linha {block['line']} (nº {block['number']}): falta ---END---.")
    mode = metadata.get("MODE")
    if mode not in {"QUIZ", "SURVEY"}:
        raise ValidationError("Informe MODE: QUIZ ou MODE: SURVEY.")
    title = metadata.get("TITLE", "")
    if not title or len(title) > 120:
        raise ValidationError("TITLE deve ter de 1 a 120 caracteres.")
    description = metadata.get("DESCRIPTION", "")
    if len(description) > 1000:
        raise ValidationError("DESCRIPTION deve ter no máximo 1000 caracteres.")
    if not questions:
        raise ValidationError("Inclua pelo menos um bloco ---QUESTION---.")
    if mode == "SURVEY" and any(question.correct is not None for question in questions):
        raise ValidationError("Enquetes (SURVEY) não aceitam CORRECT.")
    return ImportedPresentation(mode, title, description, tuple(questions))


def revise_import(draft, data):
    """Validate all batch edits from the preview; never trust browser-side limits."""
    revised = []
    title = data.get("review_title", draft.title).strip()
    description = data.get("review_description", draft.description).strip()
    if not 1 <= len(title) <= 120:
        raise ValidationError("Título revisado deve ter de 1 a 120 caracteres.")
    if len(description) > 1000:
        raise ValidationError("Descrição revisada deve ter no máximo 1000 caracteres.")
    for position, question in enumerate(draft.questions, 1):
        text = data.get(f"review_text_{position}", question.text).strip()
        if not 1 <= len(text) <= 240:
            raise ValidationError(f"Pergunta {position}: enunciado deve ter de 1 a 240 caracteres.")
        choices = []
        for index, original in enumerate(question.choices, 1):
            choice = data.get(f"review_choice_{position}_{index}", original).strip()
            if not 1 <= len(choice) <= 120:
                raise ValidationError(f"Pergunta {position}, alternativa {index}: use de 1 a 120 caracteres.")
            choices.append(choice)
        if draft.mode == "QUIZ":
            raw = data.get(f"review_correct_{position}", str(question.correct or 0))
            if not raw.isascii() or not raw.isdecimal() or len(raw) > 2:
                raise ValidationError(f"Pergunta {position}: resposta correta inválida.")
            correct = int(raw) or None
            if correct is not None and not 1 <= correct <= len(choices):
                raise ValidationError(f"Pergunta {position}: resposta correta fora das alternativas.")
        else:
            if f"review_correct_{position}" in data:
                raise ValidationError(f"Pergunta {position}: Enquete não aceita resposta correta.")
            correct = None
        revised.append(ImportedQuestion(text, tuple(choices), correct))
    return ImportedPresentation(draft.mode, title, description, tuple(revised))
