from decimal import Decimal
from django.db import models
from django.utils import timezone
from django.contrib.auth.models import User
from customers.models import Customer
from appointments.models import Appointment


class PaymentMethod(models.TextChoices):
    CASH = 'CASH', 'Cash'
    UPI = 'UPI', 'UPI / QR Code'
    CARD = 'CARD', 'Credit / Debit Card'
    NET_BANKING = 'NET_BANKING', 'Net Banking'
    OTHER = 'OTHER', 'Other'


class PaymentStatus(models.TextChoices):
    PAID = 'PAID', 'Paid'
    PARTIAL = 'PARTIAL', 'Partial'
    PENDING = 'PENDING', 'Pending'
    REFUNDED = 'REFUNDED', 'Refunded'


class InvoiceStatus(models.TextChoices):
    DRAFT = 'DRAFT', 'Draft'
    FINALIZED = 'FINALIZED', 'Finalized'
    CANCELLED = 'CANCELLED', 'Cancelled'


class Invoice(models.Model):
    invoice_number = models.CharField(max_length=30, unique=True, editable=False, db_index=True)
    appointment = models.OneToOneField(Appointment, on_delete=models.PROTECT, null=True, blank=True, related_name='invoice')
    customer = models.ForeignKey(Customer, on_delete=models.PROTECT, related_name='invoices')
    invoice_date = models.DateField(default=timezone.localdate)
    status = models.CharField(max_length=15, choices=InvoiceStatus.choices, default=InvoiceStatus.FINALIZED)
    payment_status = models.CharField(max_length=15, choices=PaymentStatus.choices, default=PaymentStatus.PENDING)

    # Preserved Spa Details Snapshot
    spa_name = models.CharField(max_length=150, default='SpaTrack Luxury Wellness & Spa')
    spa_address = models.TextField(default='108 Lotus Pavilion, Wellness Boulevard, Bangalore, Karnataka - 560001')
    spa_phone = models.CharField(max_length=50, default='+91 80 2345 6789')
    spa_email = models.EmailField(default='concierge@spatrack.com')
    spa_gstin = models.CharField(max_length=30, default='29AABCU9603R1ZM')

    # Preserved Customer Details Snapshot
    customer_name = models.CharField(max_length=150)
    customer_phone = models.CharField(max_length=30)
    customer_email = models.CharField(max_length=150, blank=True, null=True)

    # Billing Totals Breakdown
    subtotal = models.DecimalField(max_digits=12, decimal_places=2, help_text='Gross original total')
    discount = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal('0.00'))
    taxable_amount = models.DecimalField(max_digits=12, decimal_places=2, help_text='Amount after discount before tax')
    tax_percentage = models.DecimalField(max_digits=5, decimal_places=2, default=Decimal('18.00'))
    cgst_percentage = models.DecimalField(max_digits=5, decimal_places=2, default=Decimal('9.00'))
    sgst_percentage = models.DecimalField(max_digits=5, decimal_places=2, default=Decimal('9.00'))
    cgst_amount = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal('0.00'))
    sgst_amount = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal('0.00'))
    total_tax = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal('0.00'))
    grand_total = models.DecimalField(max_digits=12, decimal_places=2)
    paid_amount = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal('0.00'))
    balance_amount = models.DecimalField(max_digits=12, decimal_places=2)

    terms_and_conditions = models.TextField(
        default="1. Services once rendered are non-refundable.\n2. Please arrive 10 minutes prior to scheduled treatments.\n3. Goods & Services Tax (GST) charged as per Government of India norms."
    )
    thank_you_message = models.CharField(
        max_length=200,
        default="Thank you for visiting SpaTrack! May your mind and body remain serene and rejuvenated."
    )

    created_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name='generated_invoices')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = 'Tax Invoice'
        verbose_name_plural = 'Tax Invoices'
        ordering = ['-invoice_date', '-created_at', '-id']

    def __str__(self):
        return f"{self.invoice_number} – {self.customer_name} (₹{self.grand_total})"

    def recalculate_payment_status(self):
        """Update paid_amount, balance_amount and payment_status based on related payments."""
        total_paid = sum((p.amount for p in self.payments.all()), Decimal('0.00'))
        self.paid_amount = total_paid
        self.balance_amount = max(Decimal('0.00'), self.grand_total - total_paid)

        if self.paid_amount >= self.grand_total:
            self.payment_status = PaymentStatus.PAID
        elif self.paid_amount > Decimal('0.00'):
            self.payment_status = PaymentStatus.PARTIAL
        else:
            self.payment_status = PaymentStatus.PENDING

        self.save(update_fields=['paid_amount', 'balance_amount', 'payment_status'])


class InvoiceItem(models.Model):
    invoice = models.ForeignKey(Invoice, on_delete=models.CASCADE, related_name='items')
    service_name = models.CharField(max_length=150)
    therapist_name = models.CharField(max_length=150)
    duration_minutes = models.PositiveIntegerField()
    original_price = models.DecimalField(max_digits=10, decimal_places=2)
    discount = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal('0.00'))
    taxable_price = models.DecimalField(max_digits=10, decimal_places=2)
    tax_percentage = models.DecimalField(max_digits=5, decimal_places=2, default=Decimal('18.00'))
    tax_amount = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal('0.00'))
    final_price = models.DecimalField(max_digits=10, decimal_places=2)

    class Meta:
        verbose_name = 'Invoice Item'
        verbose_name_plural = 'Invoice Items'

    def __str__(self):
        return f"{self.service_name} ({self.therapist_name})"


class Payment(models.Model):
    receipt_number = models.CharField(max_length=30, unique=True, editable=False)
    invoice = models.ForeignKey(Invoice, on_delete=models.PROTECT, related_name='payments')
    payment_date = models.DateTimeField(default=timezone.now)
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    payment_method = models.CharField(max_length=20, choices=PaymentMethod.choices, default=PaymentMethod.CASH)
    transaction_reference = models.CharField(max_length=100, blank=True, null=True, help_text='Transaction ID, UTR or Auth Ref')
    notes = models.TextField(blank=True, null=True)
    received_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name='collected_payments')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = 'Payment Record'
        verbose_name_plural = 'Payment Records'
        ordering = ['-payment_date', '-created_at', '-id']

    def __str__(self):
        return f"{self.receipt_number} – ₹{self.amount} ({self.get_payment_method_display()})"

    def save(self, *args, **kwargs):
        if not self.receipt_number:
            year = self.payment_date.year if self.payment_date else timezone.now().year
            last_rec = Payment.objects.order_by('-id').first()
            next_id = (last_rec.id + 1) if last_rec else 1
            self.receipt_number = f"REC-{year}-{next_id:04d}"
        super().save(*args, **kwargs)
        self.invoice.recalculate_payment_status()
