from django import forms

from .models import Patient, Visit


class PatientForm(forms.ModelForm):
    class Meta:
        model = Patient
        fields = ["code", "sex", "year_of_birth"]


class VisitForm(forms.ModelForm):
    class Meta:
        model = Visit
        fields = ["reason", "temperature_c", "systolic", "diastolic"]