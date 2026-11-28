import os

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand


def _env(*names):
    for n in names:
        v = os.environ.get(n, "").strip()
        if v:
            return v
    return ""


class Command(BaseCommand):
    help = "Create or update the owner account from environment variables."

    def handle(self, *args, **opts):
        username = _env("OWNER_USERNAME", "DJANGO_SUPERUSER_USERNAME") or "owner"
        password = _env("OWNER_PASSWORD", "DJANGO_SUPERUSER_PASSWORD")
        email = _env("OWNER_EMAIL", "DJANGO_SUPERUSER_EMAIL")
        if not password:
            self.stdout.write("Password env var not set; skipping.")
            return
        User = get_user_model()
        user, created = User.objects.get_or_create(username=username, defaults={"email": email})
        user.email = email or user.email
        user.is_staff = user.is_superuser = user.is_active = True
        user.set_password(password)
        user.save()
        self.stdout.write(f"Owner '{username}' {'created' if created else 'updated'}.")