from decimal import Decimal

from django.db.models import ProtectedError
from django.test import TestCase
from django.urls import reverse

from .models import Patient, Visit


class HealthTests(TestCase):
    def test_health_reports_ok(self):
        response = self.client.get("/health")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"status": "ok"})


class PatientTests(TestCase):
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
        self.client.post(reverse("patient_list"), {"code": "P-0003", "sex": "M", "year_of_birth": 1970})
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


class VisitTests(TestCase):
    def setUp(self):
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
        normal = Visit(patient=self.patient, reason="x", temperature_c=Decimal("36.8"), systolic=118, diastolic=76)
        high_bp = Visit(patient=self.patient, reason="x", systolic=150, diastolic=95)
        self.assertTrue(fever.has_fever and fever.needs_attention)
        self.assertFalse(normal.needs_attention)
        self.assertTrue(high_bp.has_high_bp)


class DashboardTests(TestCase):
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
