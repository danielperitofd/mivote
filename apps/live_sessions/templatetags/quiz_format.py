"""Presentation-only formatting for Quiz durations."""

from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

from django import template


register = template.Library()


@register.filter
def quiz_duration(milliseconds):
    """Show a duration in pt-BR with at most two decimal places."""
    if milliseconds is None:
        return "—"
    try:
        value = Decimal(str(milliseconds))
        if not value.is_finite() or value < 0:
            return "—"
        unit = "s" if value >= 1000 else "ms"
        amount = value / 1000 if unit == "s" else value
        amount = amount.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    except (InvalidOperation, TypeError, ValueError):
        return "—"
    number = format(amount, "f")
    if "." in number:
        number = number.rstrip("0").rstrip(".")
    return f"{number.replace('.', ',')} {unit}"


@register.filter
def quiz_points(value):
    """Format integer points with pt-BR thousands separators; calculations stay numeric."""
    try:
        return f"{int(value or 0):,}".replace(",", ".")
    except (TypeError, ValueError, OverflowError):
        return "—"
