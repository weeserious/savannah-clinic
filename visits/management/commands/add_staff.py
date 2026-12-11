import getpass

from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError


class Command(BaseCommand):
    help = (
        "Create a clinic staff account, or reset an existing account's password. "
        "Prompts for the password so it never appears in shell history."
    )

    def add_arguments(self, parser):
        parser.add_argument("username")
        parser.add_argument(
            "--reset",
            action="store_true",
            help="Set a new password for an existing account instead of creating one.",
        )
        parser.add_argument(
            "--disable",
            action="store_true",
            help="Disable an existing account so it can no longer sign in (keeps its history).",
        )

    def handle(self, *args, username, reset, disable, **options):
        User = get_user_model()
        existing = User.objects.filter(username=username).first()

        if disable:
            if not existing:
                raise CommandError(f"No account named {username!r}.")
            existing.is_active = False
            existing.save(update_fields=["is_active"])
            self.stdout.write(self.style.SUCCESS(f"Disabled {username}."))
            return

        if reset and not existing:
            raise CommandError(f"No account named {username!r}.")
        if existing and not reset:
            raise CommandError(f"{username!r} already exists. Use --reset to change the password.")

        user = existing or User(username=username)
        password = getpass.getpass("Password: ")
        if password != getpass.getpass("Password (again): "):
            raise CommandError("Passwords didn't match.")
        try:
            validate_password(password, user)
        except ValidationError as e:
            raise CommandError(" ".join(e.messages)) from e

        user.set_password(password)
        user.is_active = True
        user.save()
        self.stdout.write(self.style.SUCCESS(f"{'Updated' if existing else 'Created'} {username}."))
