"""Bounded, local PDF/XLSX rendering for completed session snapshots."""
import io
import re
from pathlib import Path
from xml.sax.saxutils import escape

from openpyxl import Workbook
from openpyxl.cell import WriteOnlyCell
from openpyxl.styles import Font, PatternFill
from openpyxl.utils import get_column_letter
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.enums import TA_CENTER
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, LongTable, TableStyle, Image
from reportlab.graphics.shapes import Drawing, Rect

from .analytics import AnalyticsTooLarge


MAX_EXPORT_BYTES = 8 * 1024 * 1024
INK = colors.HexColor("#24143d")
BRAND = colors.HexColor("#5622bd")
PALE = colors.HexColor("#f0e9fa")
LOGO = Path(__file__).resolve().parents[2] / "static" / "brand" / "logo-transparent.png"


def _label(percent):
    return "Sem denominador" if percent is None else f"{percent:.1f}%"


def _paragraph(text, style):
    return Paragraph(escape(str(text)), style)


def _bar(percent):
    graphic = Drawing(150, 12)
    graphic.add(Rect(0, 1, 150, 9, fillColor=PALE, strokeColor=None))
    if percent is not None:
        graphic.add(Rect(0, 1, 150 * min(100, max(0, percent)) / 100, 9,
                         fillColor=BRAND, strokeColor=None))
    return graphic


def render_pdf(data):
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=A4, rightMargin=42, leftMargin=42,
                            topMargin=48, bottomMargin=48, title="MiVote Analytics")
    styles = getSampleStyleSheet()
    styles.add(ParagraphStyle(name="MiVoteTitle", parent=styles["Title"], textColor=INK, fontSize=19, leading=23))
    styles.add(ParagraphStyle(name="MiVoteSection", parent=styles["Heading2"], textColor=INK, fontSize=12, spaceBefore=16))
    styles.add(ParagraphStyle(name="MiVoteCell", parent=styles["BodyText"], fontSize=8, leading=11))
    cell = styles["MiVoteCell"]
    story = [
        Image(str(LOGO), width=170, height=63.5),
        _paragraph("MiVote Analytics", styles["MiVoteTitle"]),
        _paragraph("Meu Voto Inteligente · relatório de sessão finalizada", styles["Normal"]),
        Spacer(1, 12),
        _paragraph(data["presentation"].title, styles["MiVoteSection"]),
        _paragraph(f"Sessão {data['live'].created_at:%d/%m/%Y %H:%M} · {data['live'].get_kind_display()} · {data['live'].get_state_display()}", styles["Normal"]),
        Spacer(1, 12),
    ]
    summary = [
        ["Inscritos", "Elegíveis distintos", "Responderam", "Participação", "Respostas", "Perguntas"],
        [data["participant_total"], data["eligible_total"], data["respondent_total"],
         _label(data["participation"]), data["response_total"], data["question_total"]],
    ]
    table = LongTable(summary, colWidths=[85] * 6, repeatRows=1)
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), BRAND), ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("GRID", (0, 0), (-1, -1), 0.4, PALE), ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
        ("TOPPADDING", (0, 0), (-1, -1), 8),
    ]))
    story += [table, Spacer(1, 9), _paragraph(
        "Participação = pessoas elegíveis distintas que responderam ao menos uma pergunta / pessoas elegíveis distintas. "
        "Inscritos podem incluir quem nunca foi elegível.", cell)]
    if data["quiz"] and data["difficult"]:
        story.append(_paragraph("Perguntas com maior dificuldade", styles["MiVoteSection"]))
        for row in data["difficult"]:
            story.append(_paragraph(f"{row['order']}. {row['text']} · {_label(row['accuracy'])} de acertos entre {row['answered']} respostas", cell))
    if not data["questions"]:
        story.append(_paragraph("Nenhuma pergunta no snapshot desta sessão.", styles["MiVoteSection"]))
    for row in data["questions"]:
        story.append(_paragraph(f"{row['order']}. {row['text']}", styles["MiVoteSection"]))
        story.append(_paragraph(
            f"{row['answered']} respostas · {row['eligible']} elegíveis · participação {_label(row['participation'])}"
            + (f" · acertos {_label(row['accuracy'])}" if data["quiz"] else ""), cell))
        choices = [[_paragraph("Alternativa", cell), _paragraph("Respostas", cell),
                    _paragraph("Distribuição", cell)]]
        for choice in row["choices"]:
            text = f"{choice['order']}. {choice['text']}"
            if data["quiz"] and choice["is_correct"]:
                text += " (correta)"
            choices.append([_paragraph(text, cell), str(choice["count"]),
                            [_bar(choice["percent"]), _paragraph(_label(choice["percent"]), cell)]])
        if len(choices) == 1:
            choices.append([_paragraph("Sem alternativas.", cell), "", ""])
        chart = LongTable(choices, colWidths=[250, 65, 195], repeatRows=1, hAlign="LEFT")
        chart.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), PALE),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("LINEBELOW", (0, 0), (-1, -1), 0.35, colors.HexColor("#ded9e7")),
            ("TOPPADDING", (0, 0), (-1, -1), 6), ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
        ]))
        story.append(chart)
    if data["quiz"] and data["ranking"]:
        story.append(_paragraph("Ranking · apelidos informados", styles["MiVoteSection"]))
        ranking_rows = [[_paragraph("Pos.", cell), _paragraph("Apelido", cell),
                         _paragraph("Pontos", cell), _paragraph("Acertos", cell)]]
        for person in data["ranking"]:
            ranking_rows.append([person.rank, _paragraph(person.nickname, cell),
                                 person.points_total or 0, person.correct_total or 0])
        ranking_table = LongTable(ranking_rows, colWidths=[45, 250, 105, 110], repeatRows=1)
        ranking_table.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), PALE),
            ("LINEBELOW", (0, 0), (-1, -1), 0.35, colors.HexColor("#ded9e7")),
        ]))
        story.append(ranking_table)
    else:
        story.append(_paragraph("Desempenho individual omitido: sessão anônima ou sem ranking aplicável.", cell))

    def page(canvas, document):
        canvas.saveState()
        canvas.setStrokeColor(BRAND)
        canvas.line(42, 35, A4[0] - 42, 35)
        canvas.setFont("Helvetica", 8)
        canvas.setFillColor(INK)
        canvas.drawString(42, 23, "MiVote Analytics · dados do snapshot da sessão")
        canvas.drawRightString(A4[0] - 42, 23, f"Página {document.page}")
        canvas.restoreState()

    doc.build(story, onFirstPage=page, onLaterPages=page)
    if buffer.tell() > MAX_EXPORT_BYTES:
        raise AnalyticsTooLarge
    return buffer.getvalue()


FORMULA_PREFIXES = ("=", "+", "-", "@")
ILLEGAL_XML = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")


def safe_cell(value):
    """Force all user text to remain text when opened in spreadsheet software."""
    if not isinstance(value, str):
        return value
    value = ILLEGAL_XML.sub("", value)
    if value.lstrip().startswith(FORMULA_PREFIXES) or value.startswith(("\t", "\r", "\n")):
        return "'" + value
    return value


def _sheet(book, name, headers, rows, widths):
    sheet = book.create_sheet(name)
    sheet.freeze_panes = "A2"
    for index, width in enumerate(widths, 1):
        sheet.column_dimensions[get_column_letter(index)].width = width
    header_cells = []
    for title in headers:
        cell = WriteOnlyCell(sheet, value=title)
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="5622BD")
        header_cells.append(cell)
    sheet.append(header_cells)
    for row in rows:
        sheet.append([safe_cell(value) for value in row])
    return sheet


def render_xlsx(data):
    book = Workbook(write_only=True)
    summary = [
        ("Apresentação", data["presentation"].title),
        ("Sessão", str(data["live"].pk)),
        ("Estado", data["live"].get_state_display()),
        ("Inscritos", data["participant_total"]),
        ("Elegíveis distintos", data["eligible_total"]),
        ("Responderam", data["respondent_total"]),
        ("Taxa de participação (%)", data["participation"]),
        ("Respostas", data["response_total"]),
        ("Perguntas", data["question_total"]),
        ("Denominador", "Pessoas elegíveis distintas; numerador: elegíveis que responderam ao menos uma pergunta"),
    ]
    _sheet(book, "Resumo", ("Indicador", "Valor"), summary, (32, 80))
    _sheet(book, "Perguntas",
           ("Nº", "Pergunta", "Elegíveis", "Respostas", "Participação (%)", "Acertos", "Acertos (%)"),
           ((row["order"], row["text"], row["eligible"], row["answered"], row["participation"],
             row["correct"], row["accuracy"]) for row in data["questions"]), (8, 62, 15, 15, 20, 12, 16))
    _sheet(book, "Distribuição",
           ("Pergunta nº", "Alternativa nº", "Alternativa", "Correta", "Respostas", "Distribuição (%)"),
           ((row["order"], choice["order"], choice["text"],
             "Sim" if choice["is_correct"] else "Não" if data["quiz"] else "Não aplicável",
             choice["count"], choice["percent"])
            for row in data["questions"] for choice in row["choices"]), (14, 16, 62, 18, 15, 22))
    if data["has_nicknames"] and data["quiz"]:
        _sheet(book, "Desempenho individual", ("Posição", "Apelido informado", "Pontos", "Acertos", "Respostas"),
               ((person.rank, person.nickname, person.points_total or 0, person.correct_total or 0,
                 person.answered_total or 0) for person in data["ranking"]), (12, 42, 14, 14, 14))
    buffer = io.BytesIO()
    book.save(buffer)
    if buffer.tell() > MAX_EXPORT_BYTES:
        raise AnalyticsTooLarge
    return buffer.getvalue()
