"""Read-only analytics from immutable session questions and persisted votes."""
from collections import Counter, defaultdict

from .models import EligibleParticipant, Participant, Response
from .services import ranking


MAX_QUESTIONS = 100
MAX_CHOICES = 800
MAX_PARTICIPANTS = 500
MAX_RESPONSES = 35000
MAX_ELIGIBILITIES = 35000


class AnalyticsTooLarge(Exception):
    """Report exceeds a bounded synchronous export size."""


def _percentage(numerator, denominator):
    return round(numerator * 100 / denominator, 1) if denominator else None


def session_analytics(live):
    """Return factual metrics; eligibility is frozen per opened question."""
    questions_qs = live.questions.prefetch_related("choices").order_by("order")
    participants_qs = Participant.objects.filter(session=live)
    responses_qs = Response.objects.filter(session=live)
    eligibility_qs = EligibleParticipant.objects.filter(session=live)
    if (questions_qs.count() > MAX_QUESTIONS or participants_qs.count() > MAX_PARTICIPANTS
            or responses_qs.count() > MAX_RESPONSES or eligibility_qs.count() > MAX_ELIGIBILITIES):
        raise AnalyticsTooLarge
    questions = list(questions_qs)
    if sum(len(question.choices.all()) for question in questions) > MAX_CHOICES:
        raise AnalyticsTooLarge
    participants = list(participants_qs.only("id", "nickname"))
    eligible_pairs = list(eligibility_qs.values_list("question_id", "participant_id"))
    response_rows = list(responses_qs.values_list("question_id", "choice_id", "participant_id"))
    eligible_by_question = defaultdict(set)
    for question_id, participant_id in eligible_pairs:
        eligible_by_question[question_id].add(participant_id)
    eligible_people = {participant_id for _, participant_id in eligible_pairs}
    respondents = {participant_id for _, _, participant_id in response_rows} & eligible_people
    choice_counts = Counter(choice_id for _, choice_id, _ in response_rows)
    answers_by_question = Counter(question_id for question_id, _, _ in response_rows)
    respondents_by_question = defaultdict(set)
    for question_id, _, participant_id in response_rows:
        respondents_by_question[question_id].add(participant_id)
    rows = []
    quiz = live.kind == "quiz"
    for question in questions:
        answered = answers_by_question[question.pk]
        choices = list(question.choices.all())
        correct_ids = {choice.pk for choice in choices if choice.is_correct}
        correct = sum(choice_counts[choice_id] for choice_id in correct_ids) if quiz else None
        rows.append({
            "order": question.order + 1, "text": question.text,
            "eligible": len(eligible_by_question[question.pk]),
            "answered": answered,
            "participation": _percentage(len(respondents_by_question[question.pk] & eligible_by_question[question.pk]),
                                          len(eligible_by_question[question.pk])),
            "correct": correct,
            "accuracy": _percentage(correct, answered) if quiz else None,
            "choices": [{
                "order": choice.order + 1, "text": choice.text,
                "count": choice_counts[choice.pk],
                "percent": _percentage(choice_counts[choice.pk], answered),
                "is_correct": choice.is_correct if quiz else False,
            } for choice in choices],
        })
    has_nicknames = bool(participants) and all((person.nickname or "").strip() for person in participants)
    standings = ranking(live, limit=None) if quiz and has_nicknames else []
    return {
        "presentation": live.presentation,
        "live": live,
        "participant_total": len(participants),
        "eligible_total": len(eligible_people),
        "respondent_total": len(respondents),
        "participation": _percentage(len(respondents), len(eligible_people)),
        "response_total": len(response_rows),
        "question_total": len(questions),
        "questions": rows,
        "quiz": quiz,
        "has_nicknames": has_nicknames,
        "ranking": standings,
        "difficult": sorted(
            (row for row in rows if quiz and row["accuracy"] is not None and row["accuracy"] < 100),
            key=lambda row: (row["accuracy"], -row["answered"], row["order"]),
        )[:5],
    }
