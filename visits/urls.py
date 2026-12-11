from django.urls import path

from . import views

urlpatterns = [
    path("dashboard/", views.dashboard, name="dashboard"),
    path("patients/", views.patient_list, name="patient_list"),
    path("patients/<int:pk>/", views.patient_detail, name="patient_detail"),
    path(
        "patients/<int:pk>/delete-smoke-test/",
        views.delete_smoke_test_patient,
        name="delete_smoke_test_patient",
    ),
    path("health", views.health, name="health"),
]
