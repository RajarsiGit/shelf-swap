from django import template

register = template.Library()


@register.filter
def stars(rating) -> str:
    """4 -> '★★★★☆'"""
    try:
        n = max(0, min(5, int(rating)))
    except (TypeError, ValueError):
        return ""
    return "★" * n + "☆" * (5 - n)
