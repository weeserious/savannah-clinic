from datetime import timedelta

from django.contrib.auth.decorators import login_required
from django.db import connection, transaction
from django.db.models import Count, Max, Q
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from .forms import PatientForm, VisitForm
from .models import FEVER_C, HIGH_DIASTOLIC, HIGH_SYSTOLIC, Patient, Visit

# Same rule as Visit.needs_attention, expressed as a database filter.
ATTENTION = (
    Q(temperature_c__gte=FEVER_C)
    | Q(systolic__gte=HIGH_SYSTOLIC)
    | Q(diastolic__gte=HIGH_DIASTOLIC)
)


@login_required
def dashboard(request):
    week_ago = timezone.now() - timedelta(days=7)
    attention = Visit.objects.filter(ATTENTION, visited_at__gte=week_ago)
    context = {
        "patient_count": Patient.objects.count(),
        "visits_today": Visit.objects.filter(visited_at__date=timezone.localdate()).count(),
        "attention_count": attention.count(),
        "attention_visits": attention.select_related("patient")[:5],
        "recent_visits": Visit.objects.select_related("patient")[:8],
    }
    return render(request, "visits/dashboard.html", context)


@login_required
def patient_list(request):
    if request.method == "POST":
        form = PatientForm(request.POST)
        if form.is_valid():
            patient = form.save()
            return redirect("patient_detail", pk=patient.pk)
    else:
        form = PatientForm()

    query = request.GET.get("q", "").strip()
    patients = Patient.objects.annotate(
        visit_count=Count("visits"), last_visit=Max("visits__visited_at")
    ).order_by("code")
    if query:
        patients = patients.filter(code__icontains=query)

    return render(
        request,
        "visits/patient_list.html",
        {"patients": patients, "form": form, "query": query},
    )


@login_required
def patient_detail(request, pk):
    patient = get_object_or_404(Patient, pk=pk)
    if request.method == "POST":
        form = VisitForm(request.POST)
        if form.is_valid():
            visit = form.save(commit=False)
            visit.patient = patient
            visit.save()
            return redirect("patient_detail", pk=patient.pk)
    else:
        form = VisitForm()
    return render(
        request,
        "visits/patient_detail.html",
        {"patient": patient, "visits": patient.visits.all(), "form": form},
    )


# Patient codes the smoke test (scripts/smoke_test.py) uses for its test patient.
SMOKE_TEST_PREFIX = "P-SMOKE-"


@login_required
@require_POST
def delete_smoke_test_patient(request, pk):
    # Lets the smoke test remove the patient it created, so test runs against
    # the live site leave no data behind. Deliberately narrow: only patients
    # whose code has the smoke-test prefix can be deleted; real records 404.
    # Visits are PROTECTed, so they are removed first, in one transaction.
    patient = get_object_or_404(Patient, pk=pk, code__startswith=SMOKE_TEST_PREFIX)
    with transaction.atomic():
        patient.visits.all().delete()
        patient.delete()
    return redirect("patient_list")


def health(request):
    # Deliberately public: the deploy script and Prometheus probe it without logging in.
    # It reveals nothing beyond up/down.
    # Checks the database, not just that Python is running.
    # 503 tells the monitoring probe the app is unhealthy.
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
    except Exception:
        return JsonResponse({"status": "db_unavailable"}, status=503)
    return JsonResponse({"status": "ok"})
