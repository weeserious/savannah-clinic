from django import forms

from .models import Patient, Visit


class PatientForm(forms.ModelForm):
    class Meta:
        model = Patient
        fields = ["code", "sex", "year_of_birth"]
        widgets = {
            "code": forms.TextInput(attrs={"placeholder": "e.g. P-0001"}),
            "year_of_birth": forms.NumberInput(attrs={"placeholder": "e.g. 1990"}),
        }


class VisitForm(forms.ModelForm):
    class Meta:
        model = Visit
        fields = ["reason", "temperature_c", "systolic", "diastolic"]
        labels = {
            "temperature_c": "Temperature (°C)",
            "systolic": "Systolic BP (mmHg)",
            "diastolic": "Diastolic BP (mmHg)",
        }
        widgets = {
            "reason": forms.TextInput(attrs={"placeholder": "e.g. Cough and fever"}),
            "temperature_c": forms.NumberInput(attrs={"step": "0.1"}),
        }
