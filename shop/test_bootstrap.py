from io import StringIO
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core import mail
from django.core.management import call_command
from django.test import TestCase, override_settings


@override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend")
class BootstrapAdminTests(TestCase):
    def test_first_operator_can_set_their_password_by_email(self):
        email = "operator@example.test"
        with patch.dict(
            "os.environ",
            {"BOOTSTRAP_ADMIN_EMAIL": email, "BOOTSTRAP_ADMIN_PASSWORD": ""},
        ):
            call_command("bootstrap_admin", stdout=StringIO())
            operator = get_user_model().objects.get(username=email)
            self.assertTrue(operator.is_superuser)
            self.assertTrue(operator.has_usable_password())
            call_command("bootstrap_admin", stdout=StringIO())
            operator.refresh_from_db()
        response = self.client.post("/reset/", {"email": email})
        self.assertRedirects(response, "/reset/sent/")
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, [email])
        self.assertIn("/reset/", mail.outbox[0].body)
