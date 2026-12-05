from django.db import connection
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render

from .forms import PatientForm, VisitForm
from .models import Patient


def patient_list(request):
    if request.method == "POST":
        form = PatientForm(request.POST)
        if form.is_valid():
            form.save()
            return redirect("patient_list")
    else:
        form = PatientForm()
    patients = Patient.objects.order_by("code")
    return render(request, "visits/patient_list.html", {"patients": patients, "form": form})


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


def health(request):
   
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
    except Exception:
        return JsonResponse({"status": "db_unavailable"}, status=503)
    return JsonResponse({"status": "ok"})