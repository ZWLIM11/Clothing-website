import os
import secrets

from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError
from django.core.validators import validate_email


class Command(BaseCommand):
    help = "Create the first operator so they can set their password by email"

    def handle(self, **options):
        email = os.environ.get("BOOTSTRAP_ADMIN_EMAIL", "").strip().lower()
        password = os.environ.get("BOOTSTRAP_ADMIN_PASSWORD", "")
        if not email and not password:
            return
        user_model = get_user_model()
        if user_model.objects.filter(is_superuser=True).exists():
            return
        user = user_model(username=email, email=email)
        try:
            validate_email(email)
            if len(email) > user_model._meta.get_field("username").max_length:
                raise ValidationError("Operator email is too long")
            if password:
                validate_password(password, user=user)
        except ValidationError as exc:
            raise CommandError(
                "Use a valid operator email and a strong password if one is supplied."
            ) from exc
        if user_model.objects.filter(username__iexact=email).exists():
            raise CommandError(
                "The bootstrap email already belongs to another account."
            )
        # Django's password reset excludes accounts with unusable passwords.
        user_model.objects.create_superuser(
            email, email=email, password=password or secrets.token_urlsafe(48)
        )
        self.stdout.write("Initial operator created.")
