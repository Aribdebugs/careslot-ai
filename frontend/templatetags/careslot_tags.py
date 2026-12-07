"""Template helpers: ``{% load careslot_tags %}`` then ``{% t "Text" %}`` or ``{% t title %}``."""
from django import template

from ..i18n import language_of, translate

register = template.Library()


@register.simple_tag(takes_context=True)
def t(context, text):
    """The text in the visitor's language (English when no translation exists)."""
    return translate(str(text), language_of(context.get("request")))
