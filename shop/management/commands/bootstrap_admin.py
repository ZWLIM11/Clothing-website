import os

from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError
from django.core.validators import validate_email


class Command(BaseCommand):
    help = "Create the first operator using deployment secrets"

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
            validate_password(password, user=user)
        except ValidationError as exc:
            raise CommandError(
                "Use a valid operator email and a strong bootstrap password."
            ) from exc
        if user_model.objects.filter(username__iexact=email).exists():
            raise CommandError(
                "The bootstrap email already belongs to another account."
            )
        user_model.objects.create_superuser(email, email=email, password=password)
        self.stdout.write(
            "Initial operator created. Remove the bootstrap settings before the next deploy."
        )
