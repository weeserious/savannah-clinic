from decimal import Decimal

from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.utils import timezone

# Simple screening thresholds for the demo. Not clinical guidance.
FEVER_C = Decimal("38.0")
HIGH_SYSTOLIC = 140
HIGH_DIASTOLIC = 90


class Patient(models.Model):
    class Sex(models.TextChoices):
        FEMALE = "F", "Female"
        MALE = "M", "Male"
        OTHER = "O", "Other / not stated"

    # A made-up code like "P-0001", not a name or national ID.
    code = models.CharField(max_length=20, unique=True)
    sex = models.CharField(max_length=1, choices=Sex.choices)
    year_of_birth = models.PositiveSmallIntegerField(
        validators=[MinValueValidator(1900), MaxValueValidator(2100)]
    )
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.code

    @property
    def age(self):
        # Approximate: we only store the year of birth.
        return timezone.now().year - self.year_of_birth


class Visit(models.Model):
    # PROTECT: you cannot delete a patient who still has visits.
    patient = models.ForeignKey(Patient, on_delete=models.PROTECT, related_name="visits")
    visited_at = models.DateTimeField(default=timezone.now)
    reason = models.CharField(max_length=200)
    temperature_c = models.DecimalField(
        max_digits=4,
        decimal_places=1,
        null=True,
        blank=True,
        validators=[MinValueValidator(30), MaxValueValidator(45)],
    )
    systolic = models.PositiveSmallIntegerField(
        null=True,
        blank=True,
        validators=[MinValueValidator(50), MaxValueValidator(260)],
    )
    diastolic = models.PositiveSmallIntegerField(
        null=True,
        blank=True,
        validators=[MinValueValidator(30), MaxValueValidator(160)],
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-visited_at"]

    def __str__(self):
        return f"{self.patient.code} @ {self.visited_at:%Y-%m-%d}"

    @property
    def has_fever(self):
        return self.temperature_c is not None and self.temperature_c >= FEVER_C

    @property
    def has_high_bp(self):
        return (self.systolic is not None and self.systolic >= HIGH_SYSTOLIC) or (
            self.diastolic is not None and self.diastolic >= HIGH_DIASTOLIC
        )

    @property
    def needs_attention(self):
        return self.has_fever or self.has_high_bp
