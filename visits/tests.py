import re
from decimal import Decimal
from pathlib import Path
from unittest import mock

from django.contrib.auth import get_user_model
from django.core.management import CommandError, call_command
from django.db.models import ProtectedError
from django.test import TestCase, override_settings
from django.urls import reverse

from .models import Patient, Visit


class SignedInTestCase(TestCase):
    """Clinic pages require login, so these tests run as a signed-in staff member."""

    def setUp(self):
        super().setUp()
        self.user = get_user_model().objects.create_user("nurse", password="not-a-real-pass-123")
        self.client.force_login(self.user)


class HealthTests(TestCase):
    def test_health_reports_ok(self):
        response = self.client.get("/health")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"status": "ok"})

    def test_health_reports_503_when_database_is_down(self):
        # Monitoring relies on this: a broken database must not look healthy.
        with mock.patch("visits.views.connection.cursor", side_effect=Exception("db down")):
            response = self.client.get("/health")
        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.json(), {"status": "db_unavailable"})


class ModelLabelTests(TestCase):
    def test_patient_and_visit_labels(self):
        patient = Patient.objects.create(code="P-0042", sex="F", year_of_birth=1990)
        visit = Visit.objects.create(patient=patient, reason="Check-up")
        self.assertEqual(str(patient), "P-0042")
        self.assertEqual(str(visit), f"P-0042 @ {visit.visited_at:%Y-%m-%d}")


class PatientTests(SignedInTestCase):
    def test_register_patient_redirects_to_detail(self):
        response = self.client.post(
            reverse("patient_list"), {"code": "P-0001", "sex": "F", "year_of_birth": 1990}
        )
        patient = Patient.objects.get(code="P-0001")
        self.assertRedirects(response, reverse("patient_detail", args=[patient.pk]))

    def test_impossible_birth_year_is_rejected(self):
        response = self.client.post(
            reverse("patient_list"), {"code": "P-0002", "sex": "M", "year_of_birth": 1800}
        )
        self.assertEqual(response.status_code, 200)
        self.assertFalse(Patient.objects.filter(code="P-0002").exists())

    def test_duplicate_code_is_rejected(self):
        Patient.objects.create(code="P-0003", sex="F", year_of_birth=1985)
        self.client.post(
            reverse("patient_list"), {"code": "P-0003", "sex": "M", "year_of_birth": 1970}
        )
        self.assertEqual(Patient.objects.filter(code="P-0003").count(), 1)

    def test_search_filters_by_code(self):
        Patient.objects.create(code="P-0100", sex="F", year_of_birth=1990)
        Patient.objects.create(code="P-0200", sex="M", year_of_birth=1980)
        response = self.client.get(reverse("patient_list"), {"q": "0100"})
        self.assertContains(response, "P-0100")
        self.assertNotContains(response, "P-0200")

    def test_patient_with_visits_cannot_be_deleted(self):
        patient = Patient.objects.create(code="P-0004", sex="F", year_of_birth=1990)
        Visit.objects.create(patient=patient, reason="Check-up")
        with self.assertRaises(ProtectedError):
            patient.delete()


class SmokeTestCleanupTests(SignedInTestCase):
    def url(self, patient):
        return reverse("delete_smoke_test_patient", args=[patient.pk])

    def test_smoke_test_patient_and_visits_are_deleted(self):
        patient = Patient.objects.create(code="P-SMOKE-123", sex="F", year_of_birth=1988)
        Visit.objects.create(patient=patient, reason="Smoke test fever check")
        response = self.client.post(self.url(patient))
        self.assertRedirects(response, reverse("patient_list"))
        self.assertFalse(Patient.objects.filter(pk=patient.pk).exists())
        self.assertFalse(Visit.objects.exists())

    def test_real_patient_cannot_be_deleted(self):
        patient = Patient.objects.create(code="P-0042", sex="M", year_of_birth=1975)
        Visit.objects.create(patient=patient, reason="Check-up")
        self.assertEqual(self.client.post(self.url(patient)).status_code, 404)
        self.assertTrue(Patient.objects.filter(pk=patient.pk).exists())
        self.assertEqual(Visit.objects.count(), 1)

    def test_get_does_not_delete(self):
        patient = Patient.objects.create(code="P-SMOKE-124", sex="F", year_of_birth=1988)
        self.assertEqual(self.client.get(self.url(patient)).status_code, 405)
        self.assertTrue(Patient.objects.filter(pk=patient.pk).exists())

    def test_anonymous_cannot_delete(self):
        patient = Patient.objects.create(code="P-SMOKE-125", sex="F", year_of_birth=1988)
        self.client.logout()
        response = self.client.post(self.url(patient))
        self.assertEqual(response.status_code, 302)
        self.assertIn(reverse("login"), response["Location"])
        self.assertTrue(Patient.objects.filter(pk=patient.pk).exists())


class VisitTests(SignedInTestCase):
    def setUp(self):
        super().setUp()
        self.patient = Patient.objects.create(code="P-0010", sex="F", year_of_birth=1990)

    def test_log_visit_appears_on_patient_page(self):
        self.client.post(
            reverse("patient_detail", args=[self.patient.pk]),
            {"reason": "Cough", "temperature_c": "36.8", "systolic": "118", "diastolic": "76"},
        )
        response = self.client.get(reverse("patient_detail", args=[self.patient.pk]))
        self.assertContains(response, "Cough")

    def test_impossible_temperature_is_rejected(self):
        self.client.post(
            reverse("patient_detail", args=[self.patient.pk]),
            {"reason": "Test", "temperature_c": "90.0"},
        )
        self.assertEqual(Visit.objects.count(), 0)

    def test_fever_and_blood_pressure_flags(self):
        fever = Visit(patient=self.patient, reason="x", temperature_c=Decimal("38.5"))
        normal = Visit(
            patient=self.patient,
            reason="x",
            temperature_c=Decimal("36.8"),
            systolic=118,
            diastolic=76,
        )
        high_bp = Visit(patient=self.patient, reason="x", systolic=150, diastolic=95)
        self.assertTrue(fever.has_fever and fever.needs_attention)
        self.assertFalse(normal.needs_attention)
        self.assertTrue(high_bp.has_high_bp)


class DashboardTests(SignedInTestCase):
    def test_dashboard_counts_and_flags(self):
        patient = Patient.objects.create(code="P-0020", sex="M", year_of_birth=1975)
        Visit.objects.create(patient=patient, reason="Fever", temperature_c=Decimal("39.0"))
        Visit.objects.create(patient=patient, reason="Review", temperature_c=Decimal("36.5"))
        response = self.client.get(reverse("dashboard"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["patient_count"], 1)
        self.assertEqual(response.context["visits_today"], 2)
        self.assertEqual(response.context["attention_count"], 1)

    def test_root_redirects_to_dashboard(self):
        self.assertRedirects(self.client.get("/"), reverse("dashboard"))


class AuthTests(TestCase):
    PASSWORD = "not-a-real-pass-123"

    def setUp(self):
        self.user = get_user_model().objects.create_user("nurse", password=self.PASSWORD)
        self.patient = Patient.objects.create(code="P-0030", sex="F", year_of_birth=1990)

    def test_clinic_pages_require_login(self):
        for url in [
            reverse("dashboard"),
            reverse("patient_list"),
            reverse("patient_detail", args=[self.patient.pk]),
        ]:
            with self.subTest(url=url):
                response = self.client.get(url)
                self.assertRedirects(response, f"{reverse('login')}?next={url}")

    def test_anonymous_cannot_register_patient_or_log_visit(self):
        self.client.post(
            reverse("patient_list"), {"code": "P-9999", "sex": "F", "year_of_birth": 1990}
        )
        self.client.post(reverse("patient_detail", args=[self.patient.pk]), {"reason": "Sneaky"})
        self.assertFalse(Patient.objects.filter(code="P-9999").exists())
        self.assertEqual(Visit.objects.count(), 0)

    def test_health_stays_public_for_monitoring(self):
        self.assertEqual(self.client.get("/health").status_code, 200)

    def test_login_then_lands_on_requested_page(self):
        url = reverse("patient_list")
        response = self.client.post(
            reverse("login"), {"username": "nurse", "password": self.PASSWORD, "next": url}
        )
        self.assertRedirects(response, url)

    def test_login_does_not_redirect_offsite(self):
        response = self.client.post(
            reverse("login"),
            {"username": "nurse", "password": self.PASSWORD, "next": "https://evil.example/"},
        )
        self.assertRedirects(response, reverse("dashboard"))

    def test_wrong_password_is_rejected(self):
        response = self.client.post(reverse("login"), {"username": "nurse", "password": "wrong"})
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "didn't match")
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_disabled_account_cannot_sign_in(self):
        self.user.is_active = False
        self.user.save()
        self.client.post(reverse("login"), {"username": "nurse", "password": self.PASSWORD})
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_logout_requires_post_and_ends_session(self):
        self.client.force_login(self.user)
        self.assertEqual(self.client.get(reverse("logout")).status_code, 405)
        response = self.client.post(reverse("logout"))
        self.assertRedirects(response, reverse("login"))
        self.assertRedirects(
            self.client.get(reverse("dashboard")), f"{reverse('login')}?next={reverse('dashboard')}"
        )


class AddStaffCommandTests(TestCase):
    def run_cmd(self, *args, password="Clinic-Shift-2026!", confirm=None):
        answers = [password, confirm if confirm is not None else password]
        with mock.patch("getpass.getpass", side_effect=answers):
            call_command("add_staff", *args, stdout=mock.MagicMock())

    def test_creates_account_that_can_sign_in(self):
        self.run_cmd("amina")
        self.assertTrue(self.client.login(username="amina", password="Clinic-Shift-2026!"))

    def test_weak_password_is_refused(self):
        with self.assertRaises(CommandError):
            self.run_cmd("amina", password="12345678")
        self.assertFalse(get_user_model().objects.filter(username="amina").exists())

    def test_mismatched_confirmation_is_refused(self):
        with self.assertRaises(CommandError):
            self.run_cmd("amina", confirm="something-else-entirely")

    def test_existing_account_needs_reset_flag(self):
        self.run_cmd("amina")
        with self.assertRaises(CommandError):
            self.run_cmd("amina")
        self.run_cmd("amina", "--reset", password="Another-Shift-2027!")
        self.assertTrue(self.client.login(username="amina", password="Another-Shift-2027!"))

    def test_disable_blocks_sign_in(self):
        self.run_cmd("amina")
        call_command("add_staff", "amina", "--disable", stdout=mock.MagicMock())
        self.assertFalse(self.client.login(username="amina", password="Clinic-Shift-2026!"))

    def test_reset_or_disable_unknown_account_is_an_error(self):
        # A typo in the username must not silently create a new account.
        with self.assertRaises(CommandError):
            call_command("add_staff", "nobody", "--disable", stdout=mock.MagicMock())
        with self.assertRaises(CommandError):
            self.run_cmd("nobody", "--reset")
        self.assertFalse(get_user_model().objects.filter(username="nobody").exists())


DEMO = {"DEMO_USERNAME": "demo", "DEMO_PASSWORD": "clinic-demo", "DEMO_ENABLED": True}
NO_DEMO = {"DEMO_USERNAME": "", "DEMO_PASSWORD": "", "DEMO_ENABLED": False}


class DemoAccountTests(TestCase):
    @override_settings(**DEMO)
    def test_ensure_demo_user_creates_working_login(self):
        call_command("ensure_demo_user", stdout=mock.MagicMock())
        self.assertTrue(self.client.login(username="demo", password="clinic-demo"))
        user = get_user_model().objects.get(username="demo")
        self.assertFalse(user.is_staff or user.is_superuser)

    @override_settings(**DEMO)
    def test_ensure_demo_user_repairs_changed_or_disabled_account(self):
        user = get_user_model().objects.create_user("demo", password="someone-changed-it")
        user.is_active = False
        user.is_superuser = True
        user.save()
        call_command("ensure_demo_user", stdout=mock.MagicMock())
        user.refresh_from_db()
        self.assertTrue(user.is_active)
        self.assertFalse(user.is_superuser)
        self.assertTrue(self.client.login(username="demo", password="clinic-demo"))

    @override_settings(**NO_DEMO)
    def test_demo_off_creates_nothing_and_hides_credentials(self):
        call_command("ensure_demo_user", stdout=mock.MagicMock())
        self.assertFalse(get_user_model().objects.exists())
        self.assertNotContains(self.client.get(reverse("login")), "Demo login")

    @override_settings(**DEMO)
    def test_login_page_shows_demo_credentials(self):
        response = self.client.get(reverse("login"))
        self.assertContains(response, "Demo login")
        self.assertContains(response, "<code>demo</code>", html=True)
        self.assertContains(response, "<code>clinic-demo</code>", html=True)

    def test_landing_page_matches_compose_defaults(self):
        # The landing page is static HTML served by Nginx, so it can't read the
        # environment. This catches the two drifting apart.
        root = Path(__file__).resolve().parent.parent
        compose = (root / "docker-compose.yml").read_text(encoding="utf-8")
        landing = (root / "infra/vm/landing/index.html").read_text(encoding="utf-8")
        user = re.search(r"DEMO_USERNAME:\s*\$\{DEMO_USERNAME-([^}]*)\}", compose).group(1)
        password = re.search(r"DEMO_PASSWORD:\s*\$\{DEMO_PASSWORD-([^}]*)\}", compose).group(1)
        self.assertIn(f"Username: <code>{user}</code>", landing)
        self.assertIn(f"Password: <code>{password}</code>", landing)


class ProxyHttpsTests(TestCase):
    def test_request_via_nginx_https_is_treated_as_secure(self):
        # Nginx sets X-Forwarded-Proto; Django must then build https:// URLs
        # and apply its HTTPS-only CSRF checks.
        response = self.client.get("/health", headers={"x-forwarded-proto": "https"})
        self.assertTrue(response.wsgi_request.is_secure())
        self.assertFalse(self.client.get("/health").wsgi_request.is_secure())
