"""Render terminates TLS and appends the client address at the trusted hop."""

from .asgi import application as django_app


async def application(scope, receive, send):
    if scope["type"] == "http":
        scope = dict(scope, scheme="https")
        forwarded = dict(scope["headers"]).get(b"x-forwarded-for", b"")
        if forwarded:
            scope["client"] = (forwarded.decode("latin1").rsplit(",", 1)[-1].strip(), 0)
    await django_app(scope, receive, send)
