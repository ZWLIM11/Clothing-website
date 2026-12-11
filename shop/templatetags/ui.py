from django import template
from shop.models import money, ROLES

register = template.Library()
register.filter("rm", money)


@register.filter
def decimal(n):
    return f"{n//100}.{n%100:02d}"


@register.filter
def role(n):
    return ROLES.get(n, n.title())


@register.filter
def get(d, k):
    return d.get(k, "")


@register.filter
def times(a, b):
    return a * b
