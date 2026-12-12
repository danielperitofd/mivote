from decimal import Decimal

from django.template import Context, Template
from django.test import SimpleTestCase

from apps.live_sessions.templatetags.quiz_format import quiz_duration, quiz_points


class QuizDurationDisplayTests(SimpleTestCase):
    def test_formats_seconds_and_milliseconds_in_portuguese(self):
        self.assertEqual(quiz_duration(Decimal("5378.666666666667")), "5,38 s")
        self.assertEqual(quiz_duration(842), "842 ms")
        self.assertEqual(quiz_duration(842.555), "842,56 ms")
        self.assertEqual(quiz_duration(1000), "1 s")

    def test_missing_or_invalid_duration_has_no_unit(self):
        self.assertEqual(quiz_duration(None), "—")
        self.assertEqual(quiz_duration("invalid"), "—")

    def test_filter_is_available_to_quiz_templates(self):
        output = Template("{% load quiz_format %}{{ duration|quiz_duration }}").render(
            Context({"duration": Decimal("5378.666666666667")})
        )
        self.assertEqual(output, "5,38 s")


class QuizPointsDisplayTests(SimpleTestCase):
    def test_integer_points_in_portuguese(self):
        self.assertEqual(quiz_points(4000), "4.000")
        self.assertEqual(quiz_points(15000), "15.000")
        self.assertEqual(quiz_points(None), "0")
        self.assertEqual(quiz_points("invalid"), "—")
