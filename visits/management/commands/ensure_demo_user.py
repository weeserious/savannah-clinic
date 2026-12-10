from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand


class Command(BaseCommand):
    help = (
        "Create or reset the public demo account from DEMO_USERNAME / DEMO_PASSWORD. "
        "Runs at container start. Does nothing when demo mode is off."
    )

    def handle(self, *args, **options):
        if not settings.DEMO_ENABLED:
            self.stdout.write("Demo account disabled (DEMO_USERNAME/DEMO_PASSWORD not set).")
            return

        User = get_user_model()
        user, created = User.objects.get_or_create(username=settings.DEMO_USERNAME)
        # Reset on every start so the published password always works, even if
        # someone changed or disabled the account. Never give it admin rights.
        # The password is public by design, so it skips the strength rules.
        user.set_password(settings.DEMO_PASSWORD)
        user.is_active = True
        user.is_staff = False
        user.is_superuser = False
        user.save()
        self.stdout.write(f"Demo account {'created' if created else 'reset'}: {user.username}")
