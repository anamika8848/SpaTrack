from decimal import Decimal
from django.db import models
from django.contrib.auth.models import User
from customers.models import Customer
from catalog.models import Service, Package
from therapists.models import Therapist


class AppointmentSource(models.TextChoices):
    WALK_IN = 'WALK_IN', 'Walk-In'
    ONLINE = 'ONLINE', 'Online'


class AppointmentStatus(models.TextChoices):
    PENDING = 'PENDING', 'Pending Payment'
    BOOKED = 'BOOKED', 'Booked'
    CONFIRMED = 'CONFIRMED', 'Confirmed'
    IN_PROGRESS = 'IN_PROGRESS', 'In Progress'
    COMPLETED = 'COMPLETED', 'Completed'
    CANCELLED = 'CANCELLED', 'Cancelled'
    NO_SHOW = 'NO_SHOW', 'No Show'


class Appointment(models.Model):
    booking_reference = models.CharField(max_length=30, unique=True, editable=False)
    customer = models.ForeignKey(Customer, on_delete=models.PROTECT, related_name='appointments')
    source = models.CharField(max_length=15, choices=AppointmentSource.choices, default=AppointmentSource.WALK_IN)
    status = models.CharField(max_length=20, choices=AppointmentStatus.choices, default=AppointmentStatus.CONFIRMED)
    appointment_date = models.DateField(db_index=True)
    start_time = models.TimeField()
    end_time = models.TimeField()
    total_duration_minutes = models.PositiveIntegerField(default=0)
    subtotal = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal('0.00'))
    discount = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal('0.00'))
    tax_amount = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal('0.00'))
    grand_total = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal('0.00'))
    notes = models.TextField(blank=True, null=True)
    created_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name='created_appointments')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = 'Appointment'
        verbose_name_plural = 'Appointments'
        ordering = ['-appointment_date', '-start_time']

    def __str__(self):
        return f"#{self.booking_reference} - {self.customer.full_name} ({self.appointment_date})"

    def save(self, *args, **kwargs):
        if not self.booking_reference:
            last_appt = Appointment.objects.order_by('-id').first()
            next_id = (last_appt.id + 1) if last_appt else 1
            year = self.appointment_date.year if self.appointment_date else 2026
            self.booking_reference = f"APT-{year}-{next_id:04d}"
        super().save(*args, **kwargs)

    def recalculate_totals(self):
        """Recalculate subtotal, discount, tax, duration and grand_total from item snapshots."""
        items = self.items.all()
        subtotal = sum((item.original_price for item in items), Decimal('0.00'))
        discount = sum((item.discount for item in items), Decimal('0.00'))
        tax = sum((item.tax_amount for item in items), Decimal('0.00'))
        grand_total = sum((item.final_price for item in items), Decimal('0.00'))
        duration = sum((item.duration_minutes for item in items), 0)

        self.subtotal = subtotal
        self.discount = discount
        self.tax_amount = tax
        self.grand_total = grand_total
        self.total_duration_minutes = duration
        self.save(update_fields=['subtotal', 'discount', 'tax_amount', 'grand_total', 'total_duration_minutes'])

    @property
    def is_cash_payment_selected(self):
        """Check if cash payment option was selected for this appointment."""
        notes_str = self.notes or ""
        return "Cash Payment Selected" in notes_str or "[Payment Method: CASH" in notes_str

    @property
    def is_online_booking(self):
        """Returns True if appointment was created via customer online booking."""
        if self.source == AppointmentSource.ONLINE:
            if self.created_by and hasattr(self.created_by, 'profile') and self.created_by.profile.is_staff_or_admin:
                return False
            return True
        return False

    @property
    def payment_display_status(self):
        """
        User-friendly payment status:
        - 'Paid – Card'
        - 'Paid – Cash'
        - 'Pending Payment'
        """
        if hasattr(self, 'invoice') and self.invoice:
            if self.invoice.payment_status == 'PAID' or self.invoice.payments.exists():
                last_payment = self.invoice.payments.order_by('-id').first()
                if last_payment:
                    if last_payment.payment_method == 'CARD':
                        return "Paid – Card"
                    elif last_payment.payment_method == 'CASH':
                        return "Paid – Cash"
                    return f"Paid – {last_payment.get_payment_method_display()}"
                return "Paid"
            elif self.invoice.payment_status == 'PENDING':
                return "Pending Payment"

        if self.status in [AppointmentStatus.CONFIRMED, AppointmentStatus.IN_PROGRESS, AppointmentStatus.COMPLETED]:
            if hasattr(self, 'invoice') and self.invoice and self.invoice.payments.filter(payment_method='CASH').exists():
                return "Paid – Cash"
            if self.is_cash_payment_selected:
                return "Paid – Cash"
            return "Paid – Card"

        if self.status == AppointmentStatus.PENDING:
            return "Pending Payment"

        return self.get_status_display()

    @property
    def payment_method_display(self):
        """Returns the payment method string, e.g. Card, Cash."""
        if hasattr(self, 'invoice') and self.invoice and self.invoice.payments.exists():
            return self.invoice.payments.order_by('-id').first().get_payment_method_display()
        if self.is_cash_payment_selected:
            return "Cash"
        return "None"


class AppointmentItem(models.Model):
    appointment = models.ForeignKey(Appointment, on_delete=models.CASCADE, related_name='items')
    service = models.ForeignKey(Service, on_delete=models.PROTECT, related_name='appointment_items')
    package = models.ForeignKey(Package, on_delete=models.SET_NULL, null=True, blank=True, related_name='appointment_items')
    therapist = models.ForeignKey(Therapist, on_delete=models.PROTECT, related_name='assigned_sessions')
    sequence_order = models.PositiveIntegerField(default=1)
    start_time = models.TimeField()
    end_time = models.TimeField()
    duration_minutes = models.PositiveIntegerField(help_text='Preserved duration snapshot')
    original_price = models.DecimalField(max_digits=10, decimal_places=2, help_text='Preserved MRP snapshot')
    offer_price = models.DecimalField(max_digits=10, decimal_places=2, help_text='Preserved selling price snapshot')
    discount = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal('0.00'))
    tax_percentage = models.DecimalField(max_digits=5, decimal_places=2, default=Decimal('18.00'))
    tax_amount = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal('0.00'))
    final_price = models.DecimalField(max_digits=10, decimal_places=2, help_text='Final price including tax snapshot')
    status = models.CharField(max_length=20, choices=AppointmentStatus.choices, default=AppointmentStatus.CONFIRMED)
    notes = models.TextField(blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = 'Appointment Treatment Item'
        verbose_name_plural = 'Appointment Treatment Items'
        ordering = ['appointment', 'sequence_order', 'start_time']

    def __str__(self):
        return f"{self.service.name} by {self.therapist.full_name} ({self.start_time} - {self.end_time})"
