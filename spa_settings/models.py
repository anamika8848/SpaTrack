from decimal import Decimal
from django.db import models


class SpaSettings(models.Model):
    """
    Singleton model for global configurable Spa Settings.
    Ensures that only one record exists in the database.
    """
    spa_name = models.CharField(max_length=150, default="SpaTrack Luxury Wellness & Spa")
    tagline = models.CharField(max_length=255, default="Relax, Rejuvenate & Rediscover Yourself")
    logo = models.ImageField(upload_to="settings/", blank=True, null=True)
    phone = models.CharField(max_length=30, default="+91 80 2345 6789")
    email = models.EmailField(default="concierge@spatrack.com")
    address = models.TextField(default="108 Lotus Pavilion, Wellness Boulevard, Bangalore, Karnataka - 560001")
    gstin = models.CharField(max_length=30, default="29AABCU9603R1ZM", verbose_name="GSTIN / Tax ID")
    opening_hours = models.CharField(
        max_length=200,
        default="Monday – Saturday: 9:00 AM – 6:00 PM (Sunday by VIP appointment)"
    )
    appointment_interval_minutes = models.PositiveIntegerField(
        default=30,
        help_text="Default slot interval duration in minutes"
    )
    default_tax_rate = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        default=Decimal("18.00"),
        help_text="Standard applicable GST / Tax %"
    )
    invoice_prefix = models.CharField(max_length=10, default="INV", help_text="Prefix for sequential invoice codes")
    currency_symbol = models.CharField(max_length=10, default="₹")
    cancellation_notice_hours = models.PositiveIntegerField(
        default=4,
        help_text="Minimum hours required prior to booking time for cancellation"
    )
    allow_customer_cancellation = models.BooleanField(
        default=True,
        help_text="Allow customers to cancel their own appointments via the customer portal"
    )
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "Spa Settings"
        verbose_name_plural = "Spa Settings"

    def __str__(self):
        return self.spa_name

    def save(self, *args, **kwargs):
        # Force singleton pattern: primary key is always 1
        self.pk = 1
        super().save(*args, **kwargs)

    @classmethod
    def get_settings(cls):
        """Fetch or automatically create the global settings instance."""
        obj, created = cls.objects.get_or_create(pk=1)
        return obj
