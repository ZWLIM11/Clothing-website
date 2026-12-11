import secrets
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from shop.models import User


class Command(BaseCommand):
    help = "Create local-only buyer and administrator with random passwords"

    def handle(self, **opts):
        if (
            not settings.DEBUG
            or settings.DATABASES["default"]["ENGINE"] != "django.db.backends.sqlite3"
        ):
            raise CommandError("Local SQLite only")
        for name in ["buyer", "operator"]:
            if User.objects.filter(username=name).exists():
                continue
            pw = secrets.token_urlsafe(16)
            create = (
                User.objects.create_superuser
                if name == "operator"
                else User.objects.create_user
            )
            create(name, name + "@example.invalid", pw)
            self.stdout.write(name + " " + pw)
